"""The address agents talk to: the Model Context Protocol over plain HTTP posts.

Speaks revision 2026-07-28, where every request stands alone, and the earlier revisions that
start with a handshake. There are no sessions and no streams, so nothing is kept between calls.
https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http
"""

import json
from importlib import metadata
from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from moneylamp.agents import connections, tools
from moneylamp.book.models import Agent
from moneylamp.problems import Problem

NEWEST = "2026-07-28"
WITH_HANDSHAKE = ("2025-11-25", "2025-06-18", "2025-03-26")
VERSIONS = (NEWEST, *WITH_HANDSHAKE)
META = "io.modelcontextprotocol/"
SERVER = {"name": "moneylamp", "title": "Moneylamp", "version": metadata.version("moneylamp")}

INVALID_JSON, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS = -32700, -32600, -32601, -32602
HEADER_MISMATCH, UNSUPPORTED_VERSION = -32020, -32022


class Refused(Exception):
    def __init__(self, code: int, message: str, *, status: int = 400, data: Any = None):
        super().__init__(message)
        self.status = status
        self.error = {"code": code, "message": message} | ({"data": data} if data else {})


def _answer(body: dict, message_id: Any = None, status: int = 200) -> JsonResponse:
    # Without spaces: an agent reads the whole list of tools in every chat.
    short = {"separators": (",", ":")}
    answer = {"jsonrpc": "2.0", "id": message_id} | body
    return JsonResponse(answer, status=status, json_dumps_params=short)


def _read(request: HttpRequest) -> dict:
    try:
        message = json.loads(request.body)
    except (ValueError, RecursionError):
        raise Refused(INVALID_JSON, "This is not JSON.") from None
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        raise Refused(INVALID_REQUEST, "Send one JSON-RPC request at a time.")
    if not isinstance(message.get("params") or {}, dict):
        raise Refused(INVALID_PARAMS, "params must be an object.")
    return message


def _is_modern(request: HttpRequest, message: dict) -> bool:
    """Checks the version. Newer clients send it in the body and repeat it in the headers."""
    params = message.get("params") or {}
    meta = params.get("_meta") or {}
    inside = meta.get(f"{META}protocolVersion") if isinstance(meta, dict) else None
    header = request.headers.get("MCP-Protocol-Version")
    for version in (inside, header):
        if version is not None and version not in VERSIONS:
            data = {"supported": list(VERSIONS), "requested": version}
            raise Refused(UNSUPPORTED_VERSION, "Unsupported protocol version", data=data)
    if inside is None and header != NEWEST:
        return False
    expected = {"MCP-Protocol-Version": inside, "Mcp-Method": message["method"]}
    if message["method"] == "tools/call":
        expected["Mcp-Name"] = params.get("name")
    for name, value in expected.items():
        if request.headers.get(name) != value:
            raise Refused(HEADER_MISMATCH, f"The header {name} does not match the request.")
    return True


def _result(agent: Agent, request: dict, *, modern: bool) -> dict:
    method, params = request["method"], request.get("params") or {}
    if method == "tools/list":
        return {"tools": tools.listed(agent), "ttlMs": 300_000, "cacheScope": "private"}
    if method == "tools/call":
        if params.get("name") not in tools.TOOLS:
            message = f"There is no tool called {params.get('name')!r}."
            raise Refused(INVALID_PARAMS, message, status=200)
        text, failed = tools.call(agent, params["name"], params.get("arguments") or {})
        return {"content": [{"type": "text", "text": text}], "isError": failed}
    about = {"capabilities": {"tools": {}}, "instructions": tools.INSTRUCTIONS}
    if method == "server/discover":
        server = {"_meta": {f"{META}serverInfo": SERVER}, "ttlMs": 300_000, "cacheScope": "private"}
        return {"supportedVersions": list(VERSIONS)} | about | server
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in WITH_HANDSHAKE else WITH_HANDSHAKE[0]
        return {"protocolVersion": version, "serverInfo": SERVER} | about
    if method == "ping":
        return {}
    status = 404 if modern else 200
    raise Refused(NO_METHOD, f"{method} is not supported.", status=status)


@csrf_exempt
def endpoint(request: HttpRequest) -> HttpResponse:
    if request.method != "POST":
        return HttpResponse(status=405, headers={"Allow": "POST"})
    # A web page must never talk to this address through somebody's browser.
    if request.headers.get("Origin", settings.APP_URL) != settings.APP_URL:
        return _answer({"error": {"code": INVALID_REQUEST, "message": "Not allowed"}}, status=403)
    message_id = None
    try:
        agent = connections.sign_in(request.headers.get("Authorization", ""))
        message = _read(request)
        message_id = message.get("id")
        if message_id is None:
            return HttpResponse(status=202)
        modern = _is_modern(request, message)
        result = {"resultType": "complete"} if modern else {}
        return _answer({"result": result | _result(agent, message, modern=modern)}, message_id)
    except Refused as refused:
        return _answer({"error": refused.error}, message_id, refused.status)
    except Problem as problem:
        error = {"code": INVALID_REQUEST, "message": problem.message}
        response = _answer({"error": error}, message_id, problem.status)
        response["WWW-Authenticate"] = "Bearer"
        return response
