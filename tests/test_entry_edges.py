"""Mistakes an independent review found. Each one was a wrong number or a broken page."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection

from moneylamp.book.models import Budget, Version

pytestmark = pytest.mark.django_db


@pytest.fixture
def money(api):
    api.post("accounts", {"name": "Chequing", "balance": "1000"})
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "240"})
    api.post("accounts", {"name": "Dollars", "currency": "USD"})
    api.post("accounts", {"name": "Euros", "currency": "EUR"})
    return api


def spend(api, amount="10", status=200, **extra):
    return api.post("entries", {"amount": amount, "account": "Visa"} | extra, status=status)


def balance(api, name):
    accounts = api.get("accounts")["accounts"]
    return next(account["balance"] for account in accounts if account["name"] == name)


@pytest.mark.django_db(transaction=True)
def test_two_deletes_at_once_do_not_break_the_list(money, book, make_api):
    entry = spend(money)

    def delete(_):
        try:
            return make_api(book.user).client.delete(f"/api/entries/{entry['id']}")
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(delete, range(2)))
    assert sorted(answer.status_code for answer in answers) == [200, 404]
    done = next(answer.json() for answer in answers if answer.status_code == 200)
    money.post(f"actions/{done['action']}/undo")
    assert money.get("entries")["totals"]["spent"] == "10.00"
    assert not Version.objects.filter(before__sides=[]).exists()


@pytest.mark.django_db(transaction=True)
def test_two_edits_at_once_both_count(money, book, make_api):
    entry = spend(money, merchant="Shop")

    def edit(change):
        try:
            return make_api(book.user).patch(f"entries/{entry['id']}", change)
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(edit, [{"note": "kept"}, {"category": "Gifts"}]))
    now = money.get(f"entries/{entry['id']}")
    assert (now["note"], now["category"], now["merchant"]) == ("kept", "Gifts", "Shop")


def test_a_mistyped_rate_goes_away_with_its_entry(money):
    wrong = spend(money, account="Euros", home_amount="1610", date="2026-12-01")
    money.post(f"actions/{wrong['action']}/undo")
    assert spend(money, account="Euros", status=400)["field"] == "home_amount"
    entry = spend(money, account="Euros", home_amount="1610", date="2026-12-01")
    money.patch(f"entries/{entry['id']}", {"home_amount": "16.10"})
    assert spend(money, "20", account="Euros")["home_amount"] == "32.20"


def test_an_edit_leaves_the_home_value_alone(money):
    first = spend(money, account="Euros", home_amount="14.00", date="2026-12-01")
    spend(money, account="Euros", home_amount="17.00", date="2026-12-01")
    path = f"entries/{first['id']}"
    assert money.patch(path, {"amount": "10", "note": "same"})["home_amount"] == "14.00"
    assert spend(money, account="Euros")["home_amount"] == "17.00"
    assert money.patch(path, {"amount": "20"})["home_amount"] == "34.00"


def test_a_transfer_to_another_currency_asks_again_what_arrived(money):
    move = {"kind": "transfer", "account": "Chequing", "to_account": "Dollars"}
    entry = money.post("entries", move | {"amount": "139", "to_amount": "100"})
    path = f"entries/{entry['id']}"
    assert money.patch(path, {"to_account": "Euros"}, status=400)["field"] == "to_amount"
    assert money.patch(path, {"note": "trip"})["to_amount"] == "100.00"
    assert money.patch(path, {"to_account": "Visa"})["to_amount"] == "139.00"


def test_edits_undo_one_after_the_other(money):
    entry = spend(money, note="start")
    path = f"entries/{entry['id']}"
    first = money.patch(path, {"note": "first"})
    second = money.patch(path, {"note": "second"})
    money.post(f"actions/{second['action']}/undo")
    money.post(f"actions/{first['action']}/undo")
    assert money.get(path)["note"] == "start"


def test_undo_redo_and_undo_again(money):
    entry = spend(money)
    undone = money.post(f"actions/{entry['action']}/undo")
    money.post(f"actions/{undone['action']}/undo")
    assert balance(money, "Visa") == "250.00"
    money.post(f"actions/{entry['action']}/undo")
    assert balance(money, "Visa") == "240.00"


def test_a_category_total_counts_only_that_category(money):
    lines = [{"category": "Groceries", "amount": "30"}, {"category": "Gifts", "amount": "20"}]
    spend(money, "50", lines=lines)
    spend(money, "7")
    assert money.get("entries", category="Gifts")["totals"]["spent"] == "20.00"
    assert money.get("entries", category="none")["totals"]["spent"] == "7.00"
    assert money.get("entries")["totals"]["spent"] == "57.00"


def test_an_expense_that_was_a_refund_keeps_its_category(money):
    entry = spend(money, category="Clothes")
    path = f"entries/{entry['id']}"
    assert money.patch(path, {"kind": "refund"})["category"] == "Clothes"
    assert money.patch(path, {"kind": "income"})["category"] is None


def test_todays_balance_leaves_out_the_future(money, freeze_day):
    freeze_day(2026, 12, 26)
    spend(money, "100", date="2027-01-15")
    assert balance(money, "Visa") == "240.00"
    visa = next(a["id"] for a in money.get("accounts")["accounts"] if a["name"] == "Visa")
    money.post(f"accounts/{visa}/balance", {"balance": "250"})
    assert balance(money, "Visa") == "250.00"


@pytest.mark.parametrize("after", ["x", "2026-01-01", "abc_1", "2026-01-01_x", "_"])
def test_a_broken_page_mark_is_explained(money, after):
    assert money.get("entries", status=400, after=after)["field"] == "after"


def test_unreadable_text_and_impossible_rates_are_refused(money):
    assert spend(money, merchant="Shop\x00", status=400)["field"] == "merchant"
    assert money.get("entries", status=400, text="a\x00")["field"] == "text"
    huge = {"account": "Euros", "home_amount": "9000000000000"}
    assert spend(money, "1", status=400, **huge)["field"] == "home_amount"
    long = {"name": "R" * 81, "home_currency": "CAD", "time_zone": "UTC"}
    assert money.post("setup", long, status=400)["field"] == "name"


def test_an_account_named_like_a_number_stays_itself(money):
    chequing = money.get("accounts")["accounts"][0]["id"]
    money.post("accounts", {"name": str(chequing)})
    entry = spend(money, account=str(chequing))
    assert money.patch(f"entries/{entry['id']}", {"note": "x"})["account"] == str(chequing)
    assert balance(money, "Chequing") == "1000.00"
    assert spend(money, account=chequing)["account"] == "Chequing"


def test_a_rate_can_have_many_decimals(money):
    account = {"name": "Pounds", "currency": "GBP", "balance": "100", "rate": "1.8425"}
    money.post("accounts", account)
    pounds = money.get("accounts")["accounts"][-1]
    assert (pounds["balance"], pounds["home_balance"]) == ("100.00", "184.25")
    bad = {"name": "Yen", "currency": "JPY", "rate": "-1"}
    assert money.post("accounts", bad, status=400)["field"] == "rate"


def test_old_entries_of_a_closed_account_or_hidden_category_can_be_edited(money):
    entry = spend(money, category="Clothes")
    visa = next(a["id"] for a in money.get("accounts")["accounts"] if a["name"] == "Visa")
    clothes = next(c["id"] for c in money.get("categories")["categories"] if c["name"] == "Clothes")
    money.patch(f"accounts/{visa}", {"closed": True})
    money.patch(f"categories/{clothes}", {"hidden": True})
    path = f"entries/{entry['id']}"
    assert money.patch(path, {"note": "coat"})["category"] == "Clothes"
    assert money.patch(path, {"category": "Gifts"})["account"] == "Visa"
    assert "closed" in spend(money, status=400)["message"]


@pytest.mark.parametrize(
    ("method", "path", "data"),
    [
        ("post", "groups", {"name": "Flat", "people": ["S\x00am"]}),
        ("put", "plan", {"category": "Groceries", "amount": "1", "month": "9999-12"}),
        ("put", "plan", {"category": "Groceries", "amount": "1", "month": "0001-01"}),
        ("get", "plan", {"month": "9999-12"}),
        ("get", "summary", {"period": "0001", "compare": "true"}),
        ("get", "summary", {"period": "9999-12", "compare": "true"}),
        ("get", "look", {"month": "0001-01"}),
    ],
)
def test_strange_values_get_an_answer(api, method, path, data):
    text = json.dumps(data) if method != "get" else data
    more = {"content_type": "application/json"} if method != "get" else {}
    assert getattr(api.client, method)(f"/api/{path}", text, **more).status_code in {400, 422}


def test_taking_back_a_plan_twice_the_same_month_keeps_one(api):
    step = {"month": "2026-12", "amount": "5", "carry": False}
    data = {"category": "Groceries", "month": "2026-12", "steps": [step, step]}
    api.post("plan/undo", data)
    assert Budget.objects.count() == 1


def test_an_entry_has_a_limited_number_of_lines(api):
    api.post("accounts", {"name": "Visa", "kind": "card"})
    lines = [{"category": "Groceries", "amount": "1"}] * 51
    data = {"kind": "expense", "account": "Visa", "amount": "51", "lines": lines}
    assert "lines" in json.dumps(api.post("entries", data, status=400))
