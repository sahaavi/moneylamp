"""Connecting an agent: the protocol, the token and what each mode allows."""

import json
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from conftest import send_mcp
from moneylamp.agents.tools import TOOLS
from moneylamp.book.models import Agent, Entry
from moneylamp.book.setup import today

pytestmark = pytest.mark.django_db
COFFEE = {"account": "Cash", "rows": [{"description": "Coffee", "amount": "4.50"}]}
NOW = "2026-07-28"


def modern(method, name="", version=NOW, **params):
    """A request in the newest protocol version, which has no handshake."""
    meta = {"io.modelcontextprotocol/protocolVersion": version}
    headers = {"MCP-Protocol-Version": version, "Mcp-Method": method}
    if name:
        params["name"] = headers["Mcp-Name"] = name
    return {"method": method, "params": params | {"_meta": meta}}, headers


@pytest.fixture
def cash(api):
    api.post("accounts", {"name": "Cash", "kind": "cash", "balance": "100"})
    return api


def test_an_older_client_connects_with_a_handshake(make_agent):
    token = make_agent().token
    hello = {"method": "initialize", "params": {"protocolVersion": "2025-11-25"}}
    result = send_mcp(hello, token).json()["result"]
    assert result["protocolVersion"] == "2025-11-25"
    assert "get_overview" in result["instructions"]
    unknown = {"method": "initialize", "params": {"protocolVersion": "1999-01-01"}}
    assert send_mcp(unknown, token).json()["result"]["protocolVersion"] == "2025-11-25"
    ready = send_mcp({"method": "notifications/initialized", "id": None}, token)
    assert ready.status_code == 202
    tools = send_mcp({"method": "tools/list"}, token).json()["result"]["tools"]
    assert {tool["name"] for tool in tools} == set(TOOLS)
    assert send_mcp({"method": "ping"}, token).json()["result"] == {}


def test_a_new_client_connects_without_a_handshake(make_agent, cash):
    token = make_agent().token
    message, headers = modern("server/discover")
    found = send_mcp(message, token, **headers).json()["result"]
    assert NOW in found["supportedVersions"]
    message, headers = modern("tools/call", "log_transactions", arguments=COFFEE)
    result = send_mcp(message, token, **headers).json()["result"]
    assert result["resultType"] == "complete"
    assert json.loads(result["content"][0]["text"])["recorded"] == 1


def test_wrong_requests_get_the_answers_the_protocol_asks_for(make_agent):
    token = make_agent().token

    def refused(message, headers, status, code):
        answer = send_mcp(message, token, **headers)
        assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)
        return answer.json()["error"]

    message, headers = modern("tools/list", version="2031-01-01")
    assert NOW in refused(message, headers, 400, -32022)["data"]["supported"]
    message, headers = modern("tools/list")
    refused(message, headers | {"MCP-Protocol-Version": "2025-11-25"}, 400, -32020)
    refused(message, headers | {"Mcp-Method": "tools/call"}, 400, -32020)
    message, headers = modern("resources/list")
    refused(message, headers, 404, -32601)
    refused({"method": "resources/list"}, {}, 200, -32601)
    refused({"method": "tools/call", "params": {"name": "rm"}}, {}, 200, -32602)
    refused({"method": 5}, {}, 400, -32600)


def test_only_a_valid_token_from_this_place_gets_in(make_agent, client):
    call = make_agent()
    assert send_mcp({"method": "ping"}).status_code == 401
    assert send_mcp({"method": "ping"}, "made-up").status_code == 401
    assert (
        send_mcp({"method": "ping"}, call.token, Origin="https://evil.example").status_code == 403
    )
    assert client.get("/mcp").status_code == 405
    assert (
        client.get("/api/entries", headers={"Authorization": f"Bearer {call.token}"}).status_code
        == 401
    )
    assert call.token not in str(Agent.objects.values())


def test_a_removed_or_ended_connection_stops_at_once(make_agent, cash):
    call = make_agent()
    call("get_overview")
    Agent.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    ended = send_mcp({"method": "ping"}, call.token)
    assert (ended.status_code, "ended" in ended.json()["error"]["message"]) == (401, True)
    Agent.objects.update(expires_at=timezone.now() + timedelta(days=1))
    cash.delete(f"agents/{call.agent.pk}")
    assert send_mcp({"method": "ping"}, call.token).status_code == 401


def test_read_only_sees_everything_and_changes_nothing(make_agent, cash):
    call = make_agent("read")
    tools = send_mcp({"method": "tools/list"}, call.token).json()["result"]["tools"]
    assert {tool["name"] for tool in tools} == {"get_overview", "find_transactions", "get_summary"}
    assert call("get_overview")["accounts"][0]["name"] == "Cash"
    before = Entry.objects.count()
    assert "only read" in call("log_transactions", error=True, **COFFEE)["error"]
    assert Entry.objects.count() == before


def test_ask_me_first_puts_new_rows_under_to_check(make_agent, cash):
    call = make_agent("ask")
    answer = call("log_transactions", **COFFEE)
    assert (answer["recorded"], answer["to_check"][0]["why"]) == (0, "approve")
    entry = cash.get("entries")["entries"][0]["id"]
    refused = call("update_transactions", error=True, changes=[{"id": entry, "note": "x"}])
    assert "in the app" in refused["error"]


def test_ask_me_first_leaves_other_questions_alone(make_agent, cash):
    waiting = {"description": "Hotel", "amount": "80", "date": "2026-12-05", "status": "pending"}
    make_agent()("log_transactions", account="Cash", rows=[waiting])
    known = {"description": "Coffee", "amount": "4.50", "date": "2026-12-06"}
    make_agent()("log_transactions", account="Cash", rows=[known])
    december = {"from": "2026-12-01", "to": "2026-12-31"}
    make_agent("ask")("log_transactions", account="Cash", rows=[known], statement=december)
    assert [check["why"] for check in cash.get("checks")["checks"]] == ["pending"]


def test_an_agent_with_another_clock_cannot_log_tomorrow(book, make_agent, cash):
    tomorrow = str(today(book) + timedelta(days=1))
    call = make_agent()
    rows = [{"description": "Coffee", "amount": "4.50", "date": tomorrow}]
    (waits,) = call("log_transactions", account="Cash", rows=rows)["to_check"]
    assert f"today is {today(book)}" in waits["ask"]
    refused = call("set_balance", error=True, account="Cash", balance="90", date=tomorrow)
    assert f"Today is {today(book)}" in refused["error"]


def test_a_request_that_is_nested_too_deep_is_refused(make_agent):
    body = '{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": ' + '{"a":' * 100_000
    headers = {"Authorization": f"Bearer {make_agent().token}"}
    answer = Client().post("/mcp", body, content_type="application/json", headers=headers)
    assert answer.json()["error"]["code"] == -32700


def test_the_person_makes_changes_and_removes_connections(book, make_api, make_book):
    api = make_api()
    api.get("me")
    api.client.post(
        "/_allauth/browser/v1/auth/login",
        json.dumps({"email": "robin@example.com", "password": "a made-up password"}),
        content_type="application/json",
    )
    made = api.post("agents", {"name": "Codex", "mode": "ask"})
    assert made["url"].endswith("/mcp")
    assert send_mcp({"method": "ping"}, made["token"]).status_code == 200
    listed = api.get("agents")["agents"][0]
    assert (listed["name"], listed["mode"], "token" in listed) == ("Codex", "ask", False)
    assert listed["last_used_at"]
    api.patch(f"agents/{made['id']}", {"mode": "read"})
    assert api.get("agents")["agents"][0]["mode"] == "read"
    sam = make_api(make_book("Sam").user)
    sam.delete(f"agents/{made['id']}", status=404)
    assert sam.get("agents")["agents"] == []


def test_giving_an_agent_access_needs_a_recent_sign_in(make_book, make_api):
    kim = make_book("Kim").user
    kim.date_joined -= timedelta(days=1)
    kim.save()
    old = make_api(kim)  # signed in without a password moment
    answer = old.post("agents", {"name": "Claude"}, status=401)
    assert answer["code"] == "sign_in_again"
