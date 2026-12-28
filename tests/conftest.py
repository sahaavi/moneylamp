import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from django.conf import settings
from django.core.cache import cache
from django.core.files import locks
from django.core.management import call_command
from django.test import Client

from moneylamp.agents import connections as agents
from moneylamp.book.setup import create_book
from moneylamp.people.models import User

ONE_RUN = Path(tempfile.gettempdir()) / f"{settings.DATABASES['default']['TEST']['NAME']}.lock"


@pytest.hookimpl(trylast=True)
def pytest_configure(config):
    """One run at a time in a folder: two would share a database and break each other."""
    if hasattr(config, "workerinput"):  # a part of a run that already has its turn
        return
    config.one_run = ONE_RUN.open("a")  # let go when this run ends, also when it is killed
    if not locks.lock(config.one_run, locks.LOCK_EX | locks.LOCK_NB):
        config.get_terminal_writer().line("Waiting for another test run in this folder to end")
        locks.lock(config.one_run, locks.LOCK_EX)


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """The database is kept between runs, so a run that was killed leaves its rows in it."""
    with django_db_blocker.unblock():
        call_command("flush", interactive=False, verbosity=0)


@pytest.fixture
def make_book(db):
    """A made-up person with an empty book."""

    def make(name="Robin", currency="CAD", time_zone="America/Vancouver"):
        user = User.objects.create_user(f"{name.lower()}@example.com", "a made-up password")
        return create_book(user, name=name, home_currency=currency, time_zone=time_zone)

    return make


@pytest.fixture
def book(make_book):
    return make_book()


class Api:
    """Talks to the API the way the web app does."""

    def __init__(self, user=None):
        self.client = Client()
        if user:
            self.client.force_login(user)

    def _send(self, method, path, body, status):
        data = {} if body is None else {"data": json.dumps(body)}
        response = getattr(self.client, method)(
            f"/api/{path}", content_type="application/json", **data
        )
        assert response.status_code == status, response.content
        return response.json() if response.content else None

    def get(self, path, status=200, **query):
        response = self.client.get(f"/api/{path}", query)
        assert response.status_code == status, response.content
        return response.json()

    def post(self, path, body=None, status=200):
        return self._send("post", path, body, status)

    def put(self, path, body=None, status=200):
        return self._send("put", path, body, status)

    def patch(self, path, body=None, status=200):
        return self._send("patch", path, body, status)

    def delete(self, path, status=200):
        return self._send("delete", path, None, status)


@pytest.fixture
def api(book):
    return Api(book.user)


@pytest.fixture
def make_api():
    return Api


@pytest.fixture(autouse=True)
def forget_wrong_passwords():
    """The count of wrong passwords lives in the cache, which tests would otherwise share."""
    cache.clear()


@pytest.fixture
def freeze_day(monkeypatch):
    """Pretend it is this day, at noon in Vancouver."""

    def freeze(year, month, day):
        now = datetime(year, month, day, 20, tzinfo=UTC)
        monkeypatch.setattr("django.utils.timezone.now", lambda: now)

    return freeze


@pytest.fixture(autouse=True)
def a_fixed_day(freeze_day):
    """The dates in the tests are fixed, so today is too. A test can still pick another day."""
    freeze_day(2026, 12, 26)


@pytest.fixture
def make_agent(book):
    """A connected agent. Call it with a tool name and arguments, the way Claude Code does."""

    def make(mode="record", book=book, **options):
        agent, token = agents.create(book, name="Claude", mode=mode, **options)

        def call(tool, *, error=False, **arguments):
            answer = send_mcp(
                {"method": "tools/call", "params": {"name": tool, "arguments": arguments}}, token
            )
            result = answer.json()["result"]
            assert result["isError"] == error, result
            return json.loads(result["content"][0]["text"])

        call.agent, call.token = agent, token
        return call

    return make


def send_mcp(message, token="", **headers):
    return Client().post(
        "/mcp",
        json.dumps({"jsonrpc": "2.0", "id": 1} | message),
        content_type="application/json",
        headers={"Authorization": f"Bearer {token}"} | headers,
    )
