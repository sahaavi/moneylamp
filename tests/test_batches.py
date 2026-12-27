"""A whole statement in one call: nothing twice, nothing lost, unclear rows wait."""

import json
import time
from copy import deepcopy
from datetime import date
from pathlib import Path

import pytest

from moneylamp.book.batches import BatchInput, log
from moneylamp.book.models import Book, Entry, HeldRow

pytestmark = pytest.mark.django_db
STATEMENT = json.loads((Path(__file__).parent / "data" / "visa_december.json").read_text())


@pytest.fixture
def money(book, api):
    """Two rows of the statement are known already: typed groceries and the card payment."""
    start = {"as_of": "2026-12-01"}
    api.post("accounts", {"name": "Chequing", "balance": "3000"} | start)
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "240"} | start)
    typed = {"merchant": "Oak Street Grocer", "category": "Groceries", "date": "2026-12-05"}
    api.post("entries", {"amount": "64.20", "account": "Visa"} | typed)
    pay = {"kind": "transfer", "account": "Chequing", "to_account": "Visa", "date": "2026-12-14"}
    api.post("entries", {"amount": "240"} | pay)
    return api


@pytest.fixture(autouse=True)
def end_of_december(monkeypatch):
    monkeypatch.setattr("moneylamp.book.drafts.today", lambda book: DAY)
    monkeypatch.setattr("moneylamp.book.batches.today", lambda book: DAY)


DAY = date(2026, 12, 26)


def send(book, data, **options):
    return log(book, BatchInput.model_validate(data), by="Claude", **options)


def row(**changes):
    return {"date": "2026-12-10", "description": "Shop", "amount": "10"} | changes


def balance(api, name="Visa"):
    accounts = api.get("accounts")["accounts"]
    return next(account["balance"] for account in accounts if account["name"] == name)


def test_a_statement_lands_once_and_the_balance_matches(book, money):
    answer = send(book, STATEMENT)
    assert answer["recorded"] == 19
    assert [item["ref"] for item in answer["already_there"]] == ["14"]
    assert {item["ref"]: item["why"] for item in answer["to_check"]} == {
        "5": "duplicate",
        "11": "unsure",
        "23": "pending",
    }
    assert "Oak Street Grocer" in answer["to_check"][0]["ask"]
    assert answer["statement"]["adds_up"] is True

    again = send(book, STATEMENT)
    assert (again["recorded"], len(again["already_there"])) == (0, 20)
    assert HeldRow.objects.count() == 3

    decided = deepcopy(STATEMENT)
    decided["rows"][4]["if_duplicate"] = "skip"
    decided["rows"][10] |= {"sure": True, "category": "Eating out"}
    last = send(book, decided)
    assert last["recorded"] == 1
    assert [item["ref"] for item in last["to_check"]] == ["23"]
    assert last["statement"]["difference"] == "0.00"
    assert balance(money) == "2418.12"


def test_undo_takes_the_whole_batch_back_and_it_can_be_sent_again(book, money):
    answer = send(book, STATEMENT)
    money.patch(f"entries/{answer['ids'][0]}", {"category": "Gifts"})
    money.post(f"actions/{answer['action']}/undo")
    assert balance(money) == "64.20"
    assert send(book, STATEMENT)["recorded"] == 19


def test_two_equal_coffees_in_one_statement_are_two_coffees(book, money):
    coffee = row(description="SPARROW COFFEE", amount="4.75")
    assert send(book, {"account": "Visa", "rows": [coffee, coffee]})["recorded"] == 2
    assert send(book, {"account": "Visa", "rows": [coffee, coffee]})["recorded"] == 0
    assert send(book, {"account": "Visa", "rows": [coffee, coffee, coffee]})["recorded"] == 1


@pytest.mark.parametrize(("day", "asked"), [("2026-12-13", True), ("2026-12-14", False)])
def test_same_amount_within_three_days_is_asked_never_dropped(book, money, day, asked):
    send(book, {"account": "Visa", "rows": [row(description="Shop A")]})
    answer = send(book, {"account": "Visa", "rows": [row(description="Shop B", date=day)]})
    assert (answer["recorded"], len(answer["to_check"])) == ((0, 1) if asked else (1, 0))


@pytest.mark.parametrize(("day", "known"), [("2026-12-21", True), ("2026-12-22", False)])
def test_the_other_side_of_a_move_matches_up_to_seven_days(book, money, day, known):
    payment = {"date": day, "description": "PAYMENT THANK YOU", "amount": "240"}
    payment |= {"kind": "transfer", "from_account": "Chequing"}
    answer = send(book, {"account": "Visa", "rows": [payment]})
    assert (len(answer["already_there"]), answer["recorded"]) == ((1, 0) if known else (0, 1))


def test_a_move_already_logged_as_spending_is_asked(book, money):
    spent = {"amount": "500", "account": "Chequing", "merchant": "Visa bill", "date": "2026-12-11"}
    money.post("entries", spent)
    payment = row(amount="500", kind="transfer", from_account="Chequing", description="PAYMENT")
    answer = send(book, {"account": "Visa", "rows": [payment]})
    assert answer["to_check"][0]["why"] == "other_side"
    assert "Visa bill" in answer["to_check"][0]["ask"]


def test_one_bad_row_records_nothing_and_lists_every_mistake(book, money):
    before = Entry.objects.count()
    rows = [
        row(ref="a"),
        row(ref="b", date="12/09/2026"),
        row(ref="c", amount="ten"),
        row(ref="d", category="Grocery"),
        row(ref="e", amount="-4"),
    ]
    answer = send(book, {"account": "Visa", "rows": rows})
    assert (answer["recorded"], Entry.objects.count()) == (0, before)
    assert [(item["ref"], item["field"]) for item in answer["errors"]] == [
        ("b", "date"),
        ("c", "amount"),
        ("d", "category"),
        ("e", "amount"),
    ]


def test_rows_that_cannot_be_right_wait(book, money):
    rows = [
        row(ref="future", date="2027-01-15"),
    ]
    answer = send(book, {"account": "Visa", "rows": rows})
    assert {item["ref"]: item["why"] for item in answer["to_check"]} == {
        "future": "future",
    }


def test_older_rows_leave_the_starting_balance_true(book, money):
    """The person typed today's balance, then the agent sends last month's statement."""
    before = balance(money)
    rows = [row(ref="early", date="2026-11-20", amount="11")]
    about = {"from": "2026-11-01", "to": "2026-11-30", "opening": "229.00", "closing": "240.00"}
    answer = send(book, {"account": "Visa", "rows": rows, "statement": about})
    assert (answer["recorded"], answer["to_check"], balance(money)) == (1, [], before)
    assert answer["statement"] == {
        "closing": "240.00",
        "app_balance": "240.00",
        "difference": "0.00",
        "adds_up": True,
        "missing": "0.00",
    }


def test_preview_changes_nothing(book, money):
    before = Entry.objects.count()
    answer = send(book, STATEMENT | {"mode": "preview"})
    assert (answer["would_record"], answer["recorded"]) == (19, 0)
    assert (Entry.objects.count(), HeldRow.objects.count()) == (before, 0)


def test_ask_me_first_holds_every_clear_row_until_the_person_agrees(book, money):
    answer = send(book, STATEMENT, ask_first=True)
    assert answer["recorded"] == 0
    held = money.get("checks")["checks"]
    assert len(held) == 22
    ready = [item["id"] for item in held if item["why"] == "approve"]
    done = money.post("checks/answer", {"ids": ready, "answer": "record"})
    assert done["recorded"] == 19
    assert len(money.get("checks")["checks"]) == 3
    money.post(f"actions/{done['action']}/undo")
    assert balance(money) == "64.20"


def test_the_person_answers_a_held_row_in_the_app(book, money):
    send(book, STATEMENT)
    held = {item["why"]: item for item in money.get("checks")["checks"]}
    assert held["duplicate"]["match"]["merchant"] == "Oak Street Grocer"
    money.post("checks/answer", {"ids": [held["duplicate"]["id"]], "answer": "skip"})
    fix = {"category": "Eating out", "merchant": "Lemon Cafe"}
    body = {"ids": [held["unsure"]["id"]], "answer": "record", "changes": fix}
    assert money.post("checks/answer", body)["recorded"] == 1
    assert money.get("entries", text="lemon")["entries"][0]["amount"] == "37.37"
    again = send(book, STATEMENT)
    assert (again["recorded"], len(again["already_there"])) == (0, 22)
    assert [item["why"] for item in money.get("checks")["checks"]] == ["pending"]


def test_a_new_statement_replaces_old_pending_rows(book, money):
    send(book, STATEMENT)
    january = {"name": "january", "from": "2026-12-23", "to": "2026-12-26"}
    posted = row(date="2026-12-24", description="GREENLEAF MARKET", amount="23.95")
    answer = send(book, {"account": "Visa", "statement": january, "rows": [posted]})
    assert answer["recorded"] == 1
    assert "pending" not in {item["why"] for item in money.get("checks")["checks"]}


def test_nobody_answers_for_another_person(book, money, make_book, make_api):
    send(book, STATEMENT)
    held = [item["id"] for item in money.get("checks")["checks"]]
    sam = make_api(make_book("Sam").user)
    assert sam.get("checks")["checks"] == []
    sam.post("checks/answer", {"ids": held, "answer": "record"}, status=404)


def test_gate_one_a_euro_user_sends_95_rows_twice(make_book, make_api):
    """The plan's first gate: 95 rows, sent twice, land once, in under 10 seconds."""
    book = make_book("Noor", "EUR", "Europe/Paris")
    api = make_api(book.user)
    api.post("accounts", {"name": "Bank", "balance": "5000", "as_of": "2026-11-01"})
    rows = [
        {
            "date": f"2026-11-{1 + number % 30:02}",
            "description": f"SHOP {'ABCDEFGHIJKLMNOPQRS'[number % 19]} {number}",
            "amount": f"{10 + number}.{number % 100:02}",
        }
        for number in range(95)
    ]
    start = time.monotonic()
    first = send(book, {"account": "Bank", "rows": rows})
    second = send(book, {"account": "Bank", "rows": rows})
    assert time.monotonic() - start < 10
    assert (first["recorded"], second["recorded"], len(second["already_there"])) == (95, 0, 95)
    spent = sum(round(float(item["amount"]) * 100) for item in rows)
    assert balance(api, "Bank") == f"{(500000 - spent) / 100:.2f}"


def test_a_waiting_row_can_be_split_and_a_payment_corrected(api):
    api.post("accounts", {"name": "Chequing", "balance": "900"})
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "100"})
    book = Book.objects.get()
    rows = [
        {"description": "Corner shop", "amount": "30", "category": "Fun", "sure": False},
        {"description": "Payment", "amount": "50", "sure": False},
    ]
    log(book, BatchInput(account="Visa", rows=rows), by="Claude")
    payment, shop = (row["id"] for row in api.get("checks")["checks"])
    lines = [{"category": "Groceries", "amount": "20"}, {"category": "Fun", "amount": "10"}]
    api.post("checks/answer", {"ids": [shop], "answer": "record", "changes": {"lines": lines}})
    move = {"kind": "transfer", "from_account": "Chequing", "to_account": None}
    api.post("checks/answer", {"ids": [payment], "answer": "record", "changes": move})
    moved, split = api.get("entries")["entries"][:2]
    assert (moved["account"], moved["to_account"], moved["amount"]) == ("Chequing", "Visa", "50.00")
    assert [line["amount"] for line in split["lines"]] == ["20.00", "10.00"]


def test_saving_without_a_change_is_harmless(api):
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "100"})
    entry = api.post("entries", {"amount": "4.50", "account": "Visa"})["id"]
    api.patch(f"entries/{entry}", {})
    assert api.get("entries")["entries"][0]["amount"] == "4.50"
