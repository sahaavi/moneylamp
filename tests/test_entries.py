"""What a person sees when they record, change and undo, in three home currencies."""

from datetime import UTC, datetime

import pytest
from django.db import IntegrityError, connection, transaction

from moneylamp.book.models import Action, Entry, Posting

pytestmark = pytest.mark.django_db


@pytest.fixture
def money(api):
    """Robin's accounts: chequing 1,000.00 and a card with 240.00 owed."""
    start = {"as_of": "2026-11-01"}
    api.post("accounts", {"name": "Chequing", "kind": "chequing", "balance": "1000"} | start)
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "240"} | start)
    return api


def balances(api):
    return {account["name"]: account["balance"] for account in api.get("accounts")["accounts"]}


def spend(api, amount="48.72", status=200, **extra):
    data = {"kind": "expense", "amount": amount, "account": "Visa", "merchant": "Greenleaf"}
    return api.post("entries", data | extra, status=status)


def test_everyday_entries_move_the_right_balances(money):
    assert balances(money) == {"Chequing": "1000.00", "Visa": "240.00"}
    spend(money, category="Groceries")
    money.post("entries", {"kind": "income", "amount": "3000", "account": "Chequing"})
    money.post("entries", {"kind": "refund", "amount": "8.72", "account": "Visa"})
    pay = {"kind": "transfer", "amount": "240", "account": "Chequing", "to_account": "Visa"}
    money.post("entries", pay)
    assert balances(money) == {"Chequing": "3760.00", "Visa": "40.00"}


def test_a_card_payment_is_not_spending_and_a_refund_is_not_income(money):
    spend(money, "100", category="Clothes")
    money.post(
        "entries",
        {"kind": "refund", "amount": "30", "account": "Visa", "category": "Clothes"},
    )
    money.post(
        "entries",
        {"kind": "transfer", "amount": "240", "account": "Chequing", "to_account": "Visa"},
    )
    totals = money.get("entries")["totals"]
    assert totals == {"spent": "70.00", "income": "0.00"}


@pytest.mark.parametrize(
    ("currency", "amount", "left"),
    [("EUR", "12.34", "87.66"), ("JPY", "1234", "8766"), ("KWD", "1.234", "98.766")],
)
def test_any_home_currency_is_exact(make_book, make_api, currency, amount, left):
    api = make_api(make_book("Noor", currency).user)
    start = "10000" if currency == "JPY" else "100"
    api.post("accounts", {"name": "Bank", "kind": "chequing", "balance": start})
    api.post("entries", {"kind": "expense", "amount": amount, "account": "Bank"})
    assert api.get("accounts")["accounts"][0]["balance"] == left


def test_edit_delete_and_undo_put_everything_back(money):
    entry = spend(money, "48.72", category="Groceries")
    changed = money.patch(f"entries/{entry['id']}", {"amount": "47.82", "note": "typo"})
    assert (changed["amount"], changed["category"]) == ("47.82", "Groceries")
    assert balances(money)["Visa"] == "287.82"

    money.post(f"actions/{changed['action']}/undo")
    assert balances(money)["Visa"] == "288.72"

    removed = money.delete(f"entries/{entry['id']}")
    assert balances(money)["Visa"] == "240.00"
    money.get(f"entries/{entry['id']}", status=404)
    money.post(f"actions/{removed['action']}/undo")
    assert balances(money)["Visa"] == "288.72"
    history = money.get(f"entries/{entry['id']}/history")["history"]
    assert [step["kind"] for step in history] == ["add", "edit", "undo", "delete", "undo"]


def test_edits_keep_what_was_not_changed(money):
    lines = [{"category": "Groceries", "amount": "30"}, {"category": "Gifts", "amount": "20"}]
    entry = spend(money, "50", lines=lines, note="party")
    path = f"entries/{entry['id']}"
    assert len(money.patch(path, {"merchant": "Oak Grocer"})["lines"]) == 2
    assert money.patch(path, {"amount": "60"}, status=400)["field"] == "lines"
    single = money.patch(path, {"amount": "60", "category": "Gifts"})
    assert (single["category"], single["note"], single["merchant"]) == (
        "Gifts",
        "party",
        "Oak Grocer",
    )
    assert money.patch(path, {"category": None})["category"] is None
    moved = money.patch(path, {"account": "Chequing", "date": "2026-12-01"})
    assert (moved["account"], moved["date"], moved["amount"]) == ("Chequing", "2026-12-01", "60.00")
    refund = money.patch(path, {"kind": "refund"})
    assert (refund["kind"], balances(money)["Chequing"]) == ("refund", "1060.00")
    move = {"kind": "transfer", "account": "Chequing", "to_account": "Visa"}
    assert money.patch(path, move)["to_account"] == "Visa"
    assert balances(money) == {"Chequing": "940.00", "Visa": "180.00"}


def test_undo_twice_makes_one_undo(money):
    action = spend(money)["action"]
    first = money.post(f"actions/{action}/undo")
    again = money.post(f"actions/{action}/undo")
    assert first["action"] == again["action"]
    assert balances(money)["Visa"] == "240.00"
    assert Action.objects.filter(kind="undo").count() == 1


def test_undo_refuses_to_throw_away_a_later_change(money):
    entry = spend(money)
    first = money.patch(f"entries/{entry['id']}", {"note": "first"})
    money.patch(f"entries/{entry['id']}", {"note": "second"})
    problem = money.post(f"actions/{first['action']}/undo", status=409)
    assert "changed again" in problem["message"]
    assert money.get(f"entries/{entry['id']}")["note"] == "second"


def test_the_same_request_records_once(money):
    first = spend(money, request_id="tap-1")
    assert spend(money, request_id="tap-1")["id"] == first["id"]
    assert balances(money)["Visa"] == "288.72"
    assert spend(money, "50", request_id="tap-1", status=409)["code"] == "request_reused"


def test_one_entry_can_have_several_categories(money):
    lines = [{"category": "Groceries", "amount": "30"}, {"category": "Gifts", "amount": "20"}]
    entry = spend(money, "50", lines=lines)
    assert entry["lines"] == [
        {"category": "Groceries", "amount": "30.00"},
        {"category": "Gifts", "amount": "20.00"},
    ]
    problem = spend(money, "60", lines=lines, status=400)
    assert problem["field"] == "lines"
    assert "50.00" in problem["message"]


def test_foreign_card_needs_one_rate_and_then_remembers_it(money):
    account = {"name": "Euro card", "kind": "card", "currency": "EUR"}
    money.post("accounts", account)
    problem = spend(money, "10", account="Euro card", status=400)
    assert problem["field"] == "home_amount"
    entry = spend(money, "10", account="Euro card", home_amount="16.10", date="2026-12-01")
    assert (entry["amount"], entry["currency"], entry["home_amount"]) == ("10.00", "EUR", "16.10")
    later = spend(money, "20", account="Euro card", date="2026-12-05")
    assert later["home_amount"] == "32.20"
    assert money.get("entries")["totals"]["spent"] == "48.30"


def test_a_transfer_between_currencies_keeps_both_amounts(money):
    money.post("accounts", {"name": "Dollars", "kind": "savings", "currency": "USD"})
    move = {"kind": "transfer", "amount": "139", "account": "Chequing", "to_account": "Dollars"}
    assert money.post("entries", move, status=400)["field"] == "to_amount"
    entry = money.post("entries", move | {"to_amount": "100"})
    assert (entry["amount"], entry["to_amount"], entry["to_currency"]) == (
        "139.00",
        "100.00",
        "USD",
    )
    assert balances(money) == {"Chequing": "861.00", "Visa": "240.00", "Dollars": "100.00"}
    assert money.get("entries")["totals"]["spent"] == "0.00"


def test_late_evening_uses_the_day_where_the_person_lives(money, monkeypatch):
    late = datetime(2026, 12, 27, 5, 30, tzinfo=UTC)  # 21:30 on the 26th in Vancouver
    monkeypatch.setattr("django.utils.timezone.now", lambda: late)
    assert spend(money)["date"] == "2026-12-26"


def test_set_todays_balance(money):
    accounts = {a["name"]: a["id"] for a in money.get("accounts")["accounts"]}
    entry = money.post(f"accounts/{accounts['Visa']}/balance", {"balance": "250"})
    assert balances(money)["Visa"] == "250.00"
    assert money.get("entries")["totals"]["spent"] == "0.00"
    money.post(f"actions/{entry['action']}/undo")
    assert balances(money)["Visa"] == "240.00"


@pytest.mark.parametrize(
    ("change", "field", "words"),
    [
        ({"amount": "0"}, "amount", "more than zero"),
        ({"amount": "-5"}, "amount", "more than zero"),
        ({"amount": "4.567"}, "amount", "2 decimals"),
        ({"account": "Vissa"}, "account", "Visa"),
        ({"category": "Grocery"}, "category", "Groceries"),
        ({"category": "Salary"}, "category", "income"),
        ({"date": "12/09/2026"}, "date", "2026-12-09"),
        ({"date": "2036-01-01"}, "date", "future"),
        ({"kind": "gift"}, "kind", "expense"),
        ({"kind": "transfer"}, "to_account", "other account"),
        ({"colour": "red"}, "colour", ""),
    ],
)
def test_mistakes_say_what_is_wrong_and_how_to_fix_it(money, change, field, words):
    problem = spend(money, status=400, **change)
    assert problem["field"] == field
    assert words in problem["message"]
    assert not Entry.objects.filter(kind="expense").exists()


def test_nobody_reaches_another_book(money, make_book, make_api):
    entry = spend(money)
    account = money.get("accounts")["accounts"][0]["id"]
    sam = make_api(make_book("Sam").user)
    sam.get(f"entries/{entry['id']}", status=404)
    sam.patch(f"entries/{entry['id']}", {"note": "x"}, status=404)
    sam.delete(f"entries/{entry['id']}", status=404)
    sam.post(f"actions/{entry['action']}/undo", status=404)
    sam.patch(f"accounts/{account}", {"name": "Mine"}, status=404)
    spend(sam, account=account, status=400)
    assert sam.get("entries")["entries"] == []
    assert sam.get("accounts")["accounts"] == []


def test_the_database_refuses_an_entry_that_does_not_balance(money, make_book):
    entry = spend(money)
    posting = Posting.objects.filter(entry_id=entry["id"]).first()
    with pytest.raises(IntegrityError), transaction.atomic():
        Posting.objects.filter(pk=posting.pk).update(amount=1, home_amount=1)
        connection.check_constraints()
    other = make_book("Sam").categories.first()
    line = Posting.objects.get(entry_id=entry["id"], account=None)
    with pytest.raises(IntegrityError), transaction.atomic():
        Posting.objects.filter(pk=line.pk).update(category=other)
        connection.check_constraints()


def test_find_entries(money):
    spend(money, "10", merchant="Oak Grocer", category="Groceries", date="2026-11-30")
    spend(money, "20", merchant="Ridge Gas", category="Car", date="2026-12-02")
    spend(money, "30", merchant="Unknown shop", date="2026-12-03")

    def found(**query):
        return [entry["merchant"] for entry in money.get("entries", **query)["entries"]]

    assert found(text="oak") == ["Oak Grocer"]
    assert found(category="Car") == ["Ridge Gas"]
    assert found(category="none") == ["Unknown shop"]
    assert found(since="2026-12-01", until="2026-12-02") == ["Ridge Gas"]
    assert found(kind="expense", minimum="25") == ["Unknown shop"]
    page = money.get("entries", kind="expense", limit=2)
    assert [entry["merchant"] for entry in page["entries"]] == ["Unknown shop", "Ridge Gas"]
    assert page["totals"]["spent"] == "60.00"
    more = money.get("entries", kind="expense", limit=2, after=page["next"])
    assert [entry["merchant"] for entry in more["entries"]] == ["Oak Grocer"]
