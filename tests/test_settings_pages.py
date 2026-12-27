import csv
import io
import json
import time

import pytest
from allauth.mfa.totp.internal.auth import format_hotp_value, hotp_value
from django.core.management import CommandError, call_command
from django.test import Client
from tests.test_people import PASSWORD, SIGN_IN, sign_up

from moneylamp.agents.connections import create
from moneylamp.book.models import Book

ROOT = "/_allauth/browser/v1/"
TOTP = f"{ROOT}account/authenticators/totp"


def send(client, method, path, body=None):
    data = {} if body is None else {"data": json.dumps(body)}
    return getattr(client, method)(path, content_type="application/json", **data)


@pytest.fixture
def robin(db):
    client = Client()
    assert sign_up(client, "robin@example.com") == 200
    return client


def sign_in(client, password=PASSWORD):
    return send(client, "post", SIGN_IN, {"email": "robin@example.com", "password": password})


def turn_on_codes(client):
    """The password is asked for once more, even right after signing in."""
    assert send(client, "post", TOTP, {"code": "123123"}).status_code in {400, 401}
    send(client, "post", f"{ROOT}auth/reauthenticate", {"password": PASSWORD})
    secret = client.get(TOTP).json()["meta"]["secret"]
    code = format_hotp_value(hotp_value(secret, int(time.time()) // 30))
    answer = send(client, "post", TOTP, {"code": code})
    assert answer.status_code == 200, answer.content
    return client.get(f"{ROOT}account/authenticators/recovery-codes").json()["data"]


def test_a_second_step_at_sign_in_and_a_way_back(robin):
    codes = turn_on_codes(robin)["unused_codes"]
    phone = Client()
    answer = sign_in(phone)
    assert answer.status_code == 401
    assert phone.get("/api/me").json()["signed_in"] is False
    step = f"{ROOT}auth/2fa/authenticate"
    assert send(phone, "post", step, {"code": "123123"}).status_code == 400
    assert send(phone, "post", step, {"code": codes[0]}).status_code == 200
    assert phone.get("/api/me").json()["signed_in"] is True


def test_a_code_still_counts_while_the_password_is_typed(robin, monkeypatch):
    now = time.time()
    send(robin, "post", f"{ROOT}auth/reauthenticate", {"password": PASSWORD})
    secret = robin.get(TOTP).json()["meta"]["secret"]
    code = format_hotp_value(hotp_value(secret, int(now) // 30))
    monkeypatch.setattr(time, "time", lambda: now + 60)
    assert send(robin, "post", TOTP, {"code": code}).status_code == 400
    monkeypatch.setattr(time, "time", lambda: now + 30)
    assert send(robin, "post", TOTP, {"code": code}).status_code == 200


def test_devices_are_listed_and_signed_out(robin):
    phone = Client()
    assert sign_in(phone).status_code == 200
    sessions = robin.get(f"{ROOT}auth/sessions").json()["data"]
    other = [session["id"] for session in sessions if not session["is_current"]]
    assert len(sessions) == 2
    send(robin, "delete", f"{ROOT}auth/sessions", {"sessions": other})
    assert phone.get("/api/me").json()["signed_in"] is False
    assert robin.get("/api/me").json()["signed_in"] is True


def test_a_new_password_signs_out_the_other_devices(robin):
    phone = Client()
    sign_in(phone)
    change = {"current_password": PASSWORD, "new_password": "another made-up one"}
    assert send(robin, "post", f"{ROOT}account/password/change", change).status_code == 200
    assert robin.get("/api/me").json()["signed_in"] is True
    assert phone.get("/api/me").json()["signed_in"] is False


def test_a_browser_left_open_cannot_change_the_email(robin, monkeypatch):
    later = time.time() + 3600
    monkeypatch.setattr(time, "time", lambda: later)
    path = f"{ROOT}account/email"
    assert send(robin, "post", path, {"email": "other@example.com"}).status_code == 401


def test_who_runs_the_server_lets_a_locked_out_person_back_in(robin, capsys):
    turn_on_codes(robin)
    setup = {"name": "Robin", "home_currency": "CAD", "time_zone": "Europe/Paris"}
    send(robin, "post", "/api/setup", setup)
    agent, _ = create(Book.objects.get(), name="Not mine", mode="record")
    call_command("new_password", "Robin@example.com")
    agent.refresh_from_db()
    assert agent.removed_at  # whoever took over the account may have connected it
    password = capsys.readouterr().out.split(": ")[1].strip()
    assert robin.get("/api/me").json()["signed_in"] is False
    assert sign_in(Client()).status_code == 400
    assert sign_in(Client(), password).status_code == 200
    with pytest.raises(CommandError):
        call_command("new_password", "nobody@example.com")


def test_name_and_time_zone_change_and_the_currency_until_the_first_entry(api):
    values = {"name": "Rob", "home_currency": "EUR", "time_zone": "Europe/Paris"}
    assert api.put("book", values)["home_currency"] == "EUR"
    api.post("accounts", {"name": "Cash", "balance": "5"})
    assert api.put("book", values | {"name": "Robin"})["currency_locked"] is True
    refused = api.put("book", values | {"home_currency": "USD"}, status=400)
    assert refused["field"] == "home_currency"
    assert api.put("book", values | {"time_zone": "Mars"}, status=400)["field"] == "time_zone"


def test_the_download_holds_every_entry_once(api):
    api.post("accounts", {"name": "Visa", "kind": "card"})
    api.post("accounts", {"name": "Dollars", "currency": "USD", "balance": "50", "rate": "1.4"})
    lines = [{"category": "Fun", "amount": "4"}, {"category": "Gifts", "amount": "6"}]
    api.post("entries", {"amount": "10", "account": "Dollars", "merchant": "Kiosk", "lines": lines})
    api.post("entries", {"amount": "3", "account": "Visa", "merchant": "=SUM(A1)", "note": "-x"})
    api.post("entries", {"amount": "9", "account": "Visa", "kind": "income"})
    gone = api.post("entries", {"amount": "99", "account": "Visa"})["id"]
    api.delete(f"entries/{gone}")
    answer = api.client.get("/api/export.csv")
    assert "attachment" in answer["Content-Disposition"]
    rows = list(csv.DictReader(io.StringIO(answer.content.decode())))
    assert [(row["name"], row["category"], row["amount"], row["home_amount"]) for row in rows] == [
        ("", "", "50.00", "70.00"),
        ("Kiosk", "Fun", "-4.00", "-5.60"),
        ("Kiosk", "Gifts", "-6.00", "-8.40"),
        ("'=SUM(A1)", "", "-3.00", ""),
        ("", "", "9.00", ""),
    ]
    assert rows[3]["note"] == "'-x"
