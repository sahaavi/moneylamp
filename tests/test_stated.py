"""A balance that was given for a day stays true, whatever is recorded later."""

import random
from datetime import date, timedelta

import pytest
from django.db import connection

from moneylamp.book import ledger


@pytest.fixture
def money(api):
    start = {"as_of": "2026-10-01"}
    api.post("accounts", {"name": "Chequing", "balance": "5000"} | start)
    api.post("accounts", {"name": "Fund", "kind": "investment", "balance": "1000"} | start)
    return api


def account(api, name="Fund"):
    return next(one for one in api.get("accounts")["accounts"] if one["name"] == name)


def value(api, amount, day, name="Fund", **more):
    path = f"accounts/{account(api, name)['id']}/balance"
    return api.post(path, {"balance": amount, "date": day}, **more)


def deposit(api, amount, day, name="Fund"):
    move = {"kind": "transfer", "account": "Chequing", "to_account": name}
    return api.post("entries", move | {"amount": amount, "date": day})


def fund(api, name="Fund"):
    now = account(api, name)
    return now["balance"], now["put_in"], str(now["valued_on"])


def test_an_investment_is_what_was_put_in_and_its_growth(money):
    assert fund(money) == ("1000.00", "1000.00", "2026-10-01")
    deposit(money, "500", "2026-11-10")
    value(money, "1740", "2026-11-30")
    assert fund(money) == ("1740.00", "1500.00", "2026-11-30")
    deposit(money, "200", "2026-12-10")
    assert fund(money) == ("1940.00", "1700.00", "2026-11-30")
    rows = {
        row["date"]: row for row in money.get(f"accounts/{account(money)['id']}/balances")["rows"]
    }
    assert rows["2026-11-29"] | {"date": ""} == {
        "date": "",
        "balance": "1500.00",
        "put_in": "1500.00",
    }
    assert rows["2026-11-30"]["balance"] == "1740.00"
    assert money.get("entries")["totals"] == {"income": "0.00", "spent": "0.00"}


def test_a_deposit_recorded_after_the_value_is_not_counted_twice(money):
    """The broker's statement comes first, the bank's a week later."""
    value(money, "1740", "2026-11-30")
    late = deposit(money, "500", "2026-11-10")
    assert fund(money) == ("1740.00", "1500.00", "2026-11-30")
    money.patch(f"entries/{late['id']}", {"amount": "600"})
    assert fund(money) == ("1740.00", "1600.00", "2026-11-30")
    money.patch(f"entries/{late['id']}", {"date": "2026-12-01"})
    assert fund(money) == ("2340.00", "1600.00", "2026-11-30")
    money.delete(f"entries/{late['id']}")
    assert fund(money) == ("1740.00", "1000.00", "2026-11-30")


def test_a_forgotten_purchase_makes_the_correction_smaller(money):
    value(money, "4900", "2026-12-20", "Chequing")
    spent = {"kind": "expense", "account": "Chequing", "amount": "100", "date": "2026-12-15"}
    entry = money.post("entries", spent)
    assert account(money, "Chequing")["balance"] == "4900.00"
    correction = next(e for e in money.get("entries")["entries"] if e["kind"] == "correction")
    assert correction["amount"] == "0.00"
    money.post(f"actions/{entry['action']}/undo")
    assert account(money, "Chequing")["balance"] == "4900.00"
    # The balance of a past day has all of that day. Today's balance has what is there by now.
    money.post("entries", spent | {"date": "2026-12-20"})
    assert account(money, "Chequing")["balance"] == "4900.00"
    value(money, "4500", "2026-12-26", "Chequing")
    money.post("entries", spent | {"date": "2026-12-26"})
    assert account(money, "Chequing")["balance"] == "4400.00"


def test_a_value_can_be_confirmed_deleted_and_brought_back(money):
    first = value(money, "1000", "2026-10-31")
    assert fund(money) == ("1000.00", "1000.00", "2026-10-31")
    assert value(money, "1000", "2026-10-31", status=400)["code"] == "nothing_to_do"
    value(money, "1300", "2026-11-30")
    first = money.delete(f"entries/{first['id']}")
    deposit(money, "100", "2026-10-15")
    assert fund(money) == ("1300.00", "1100.00", "2026-11-30")
    money.post(f"actions/{first['action']}/undo")
    rows = {
        row["date"]: row for row in money.get(f"accounts/{account(money)['id']}/balances")["rows"]
    }
    assert (rows["2026-10-31"]["balance"], rows["2026-11-30"]["balance"]) == ("1000.00", "1300.00")


@pytest.mark.parametrize("seed", range(3))
def test_the_order_of_recording_never_matters(money, seed):
    dice, start = random.Random(seed), date(2026, 10, 2)
    days = [str(start + timedelta(days=number)) for number in dice.sample(range(80), 16)]
    values = {day: f"{dice.randint(900, 3000)}.00" for day in days[:6]}
    steps = [(value, amount, day) for day, amount in values.items()]
    steps += [(deposit, str(dice.randint(10, 400)), day) for day in days[6:]]
    dice.shuffle(steps)
    actions = [step(money, amount, day)["action"] for step, amount, day in steps]
    for action in dice.sample(actions, 4):
        undone = money.post(f"actions/{action}/undo")
        money.post(f"actions/{undone['action']}/undo")
    rows = {
        row["date"]: row for row in money.get(f"accounts/{account(money)['id']}/balances")["rows"]
    }
    assert {day: rows[day]["balance"] for day in values} == values


def test_a_value_in_another_currency(money):
    foreign = {"name": "US fund", "kind": "investment", "currency": "USD", "balance": "100"}
    money.post("accounts", foreign | {"as_of": "2026-10-01", "rate": "1.40"})
    value(money, "150", "2026-11-30", "US fund")
    move = {"kind": "transfer", "account": "Chequing", "to_account": "US fund", "amount": "28"}
    money.post("entries", move | {"to_amount": "20", "date": "2026-11-15"})
    now = account(money, "US fund")
    assert (now["balance"], now["put_in"], now["home_balance"]) == ("150.00", "120.00", "210.00")


def history(api, name="Fund"):
    rows = api.get(f"accounts/{account(api, name)['id']}/balances")["rows"]
    return {row["date"]: row["balance"] for row in rows}


def test_the_starting_balance_stays_true_too(money):
    """What is recorded from before it only adds history."""
    deposit(money, "300", "2026-10-20")
    deposit(money, "500", "2026-09-28")
    assert fund(money) == ("1300.00", "1300.00", "2026-10-01")
    seen = history(money, "Chequing")
    assert (seen["2026-09-28"], seen["2026-10-01"], seen["2026-10-20"]) == (
        "5000.00",
        "5000.00",
        "4700.00",
    )
    worth = {row["date"]: row["net"] for row in money.get("worth")["rows"]}
    assert worth == {
        "2026-09-30": "6000.00",
        "2026-10-31": "6000.00",
        "2026-11-30": "6000.00",
        "2026-12-26": "6000.00",
    }


def test_an_older_value_becomes_the_starting_balance(money):
    done = value(money, "900", "2026-09-28")
    assert fund(money) == ("1000.00", "900.00", "2026-10-01")
    assert history(money)["2026-09-28"] == "900.00"
    kinds = [entry["kind"] for entry in money.get("entries", account="Fund")["entries"]]
    assert kinds == ["correction", "opening"]
    money.post(f"actions/{done['action']}/undo")
    assert fund(money) == ("1000.00", "1000.00", "2026-10-01")


def test_the_first_value_is_the_starting_balance(money):
    money.post("accounts", {"name": "Old plan", "kind": "investment"})
    value(money, "5000", "2026-11-30", "Old plan")
    now = account(money, "Old plan")
    assert (now["balance"], now["put_in"]) == ("5000.00", "5000.00")
    value(money, "5100", "2026-12-20", "Old plan")
    now = account(money, "Old plan")
    assert (now["balance"], now["put_in"]) == ("5100.00", "5000.00")
    # A new one starts with nothing, and says so.
    money.post("accounts", {"name": "New plan", "kind": "investment", "balance": "0"})
    value(money, "10", "2026-12-26", "New plan")
    assert account(money, "New plan")["put_in"] == "0.00"


@pytest.mark.parametrize("worth", ["230.00", "150.00"])
def test_the_first_value_after_a_deposit_is_growth_or_a_loss(money, worth):
    """What went in before is known, so the investment started with nothing."""
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    deposit(money, "200", "2026-12-05", "New fund")
    done = value(money, worth, "2026-12-20", "New fund")
    assert fund(money, "New fund") == (worth, "200.00", "2026-12-20")
    seen = history(money, "New fund")
    days = ("2026-12-05", "2026-12-19", "2026-12-20")
    assert [seen[day] for day in days] == ["200.00", "200.00", worth]
    money.post(f"actions/{done['action']}/undo")
    assert fund(money, "New fund") == ("200.00", "200.00", "None")


def test_a_value_from_before_the_first_deposit_says_what_was_there(money):
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    deposit(money, "200", "2026-12-05", "New fund")
    value(money, "1230", "2026-12-20", "New fund")
    older = value(money, "1000", "2026-12-01", "New fund")
    assert fund(money, "New fund") == ("1230.00", "1200.00", "2026-12-20")
    money.post(f"actions/{older['action']}/undo")
    assert fund(money, "New fund") == ("1230.00", "200.00", "2026-12-20")


def test_a_first_value_without_a_deposit_before_it_is_the_start(money):
    """Money that only went out was there before. Other accounts do not grow."""
    money.post("accounts", {"name": "Old plan", "kind": "investment"})
    move = {"kind": "transfer", "account": "Old plan", "to_account": "Chequing", "amount": "50"}
    money.post("entries", move | {"date": "2026-12-05"})
    deposit(money, "20", "2026-12-22", "Old plan")
    value(money, "500", "2026-12-20", "Old plan")
    assert fund(money, "Old plan") == ("520.00", "520.00", "2026-12-20")
    money.post("accounts", {"name": "Savings", "kind": "savings"})
    deposit(money, "200", "2026-12-05", "Savings")
    value(money, "230", "2026-12-20", "Savings")
    assert history(money, "Savings")["2026-12-05"] == "230.00"


def test_without_its_deposit_the_first_value_is_the_start_again(money):
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    late = deposit(money, "200", "2026-12-05", "New fund")
    value(money, "230", "2026-12-20", "New fund")
    undone = money.post(f"actions/{late['action']}/undo")
    assert fund(money, "New fund") == ("230.00", "230.00", "2026-12-20")
    assert money.get(f"accounts/{account(money, 'New fund')['id']}/balances")["rows"][-1] == {
        "date": "2026-12-26",
        "balance": "230.00",
        "put_in": "230.00",
    }
    value(money, "240", "2026-12-24", "New fund")
    assert fund(money, "New fund") == ("240.00", "230.00", "2026-12-24")
    money.post(f"actions/{undone['action']}/undo")
    assert fund(money, "New fund") == ("240.00", "200.00", "2026-12-24")
    money.patch(f"entries/{late['id']}", {"date": "2026-12-25"})
    assert fund(money, "New fund") == ("440.00", "430.00", "2026-12-24")


def test_without_its_deposit_the_days_before_the_first_value_are_right_too(money):
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    late = deposit(money, "200", "2026-12-05", "New fund")
    move = {"kind": "transfer", "account": "New fund", "to_account": "Chequing", "amount": "50"}
    money.post("entries", move | {"date": "2026-12-07"})
    value(money, "230", "2026-12-20", "New fund")
    money.delete(f"entries/{late['id']}")
    seen = history(money, "New fund")
    assert (seen["2026-12-07"], seen["2026-12-20"]) == ("230.00", "230.00")


def test_a_deposit_on_the_day_of_the_first_value_is_in_it(money):
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    first = deposit(money, "200", "2026-12-20", "New fund")
    value(money, "230", "2026-12-20", "New fund")
    assert fund(money, "New fund") == ("230.00", "200.00", "2026-12-20")
    money.delete(f"entries/{first['id']}")
    deposit(money, "200", "2026-12-20", "New fund")
    assert fund(money, "New fund") == ("230.00", "200.00", "2026-12-20")


def test_a_deposit_recorded_after_the_value_of_today_is_not_in_it(money):
    """Without the older deposit, the value is the start and the new deposit comes on top."""
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    first = deposit(money, "200", "2026-12-05", "New fund")
    value(money, "230", "2026-12-26", "New fund")
    deposit(money, "100", "2026-12-26", "New fund")
    assert fund(money, "New fund") == ("330.00", "300.00", "2026-12-26")
    money.post(f"actions/{first['action']}/undo")
    assert fund(money, "New fund") == ("330.00", "330.00", "2026-12-26")
    last = money.get(f"accounts/{account(money, 'New fund')['id']}/balances")["rows"][-1]
    assert (last["balance"], last["put_in"]) == ("330.00", "330.00")


def move_to_dhaka(api, freeze_day):
    """Noon of December 26 in Vancouver was December 27 there already."""
    freeze_day(2026, 12, 28)
    book = {"name": "Robin", "home_currency": "CAD", "time_zone": "Asia/Dhaka"}
    assert api.put("book", book)["time_zone"] == "Asia/Dhaka"


def test_another_time_zone_changes_no_figure_of_an_investment(money, freeze_day):
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    move = {"kind": "transfer", "account": "New fund", "to_account": "Chequing", "amount": "50"}
    money.post("entries", move | {"date": "2026-11-07"})
    first = deposit(money, "200", "2026-12-05", "New fund")
    value(money, "230", "2026-12-26", "New fund")
    deposit(money, "100", "2026-12-26", "New fund")
    money.post(f"actions/{first['action']}/undo")

    def figures():
        days = money.get(f"accounts/{account(money, 'New fund')['id']}/balances")["rows"]
        worth = {row["date"]: row["net"] for row in money.get("worth")["rows"]}
        known = [row for row in days if row["date"] <= "2026-12-26"]  # it may be a day later there
        return fund(money, "New fund"), known, worth["2026-11-30"]

    before = figures()
    assert before[0] == ("330.00", "330.00", "2026-12-26")
    move_to_dhaka(money, freeze_day)
    assert figures() == before


def test_another_time_zone_does_not_move_a_purchase_into_a_balance(money, freeze_day):
    """The balance of today had no purchase from after it, also when it is worked out again."""
    value(money, "4900", "2026-12-26", "Chequing")
    spent = {"kind": "expense", "account": "Chequing", "amount": "100", "date": "2026-12-26"}
    money.post("entries", spent)
    move_to_dhaka(money, freeze_day)
    money.post("entries", spent | {"date": "2026-12-15"})
    assert account(money, "Chequing")["balance"] == "4800.00"


def move_to(api, zone):
    book = {"name": "Robin", "home_currency": "CAD", "time_zone": zone}
    assert api.put("book", book)["time_zone"] == zone


def test_the_first_of_two_values_for_a_day_is_the_start(money):
    """The first one was given for yesterday. Further west, the second one is for today."""
    move_to(money, "Asia/Dhaka")
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    first = deposit(money, "200", "2026-12-05", "New fund")
    value(money, "230", "2026-12-26", "New fund")
    move_to(money, "America/Vancouver")
    value(money, "210", "2026-12-26", "New fund")
    money.post(f"actions/{first['action']}/undo")
    assert fund(money, "New fund") == ("210.00", "230.00", "2026-12-26")
    days = money.get(f"accounts/{account(money, 'New fund')['id']}/balances")["rows"]
    assert (days[-1]["balance"], days[-1]["put_in"]) == ("210.00", "230.00")


@pytest.mark.parametrize("when", ["before", "after"])
def test_another_kind_of_account_keeps_its_days(money, when):
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    late = deposit(money, "200", "2026-12-05", "New fund")
    move = {"kind": "transfer", "account": "New fund", "to_account": "Chequing", "amount": "50"}
    money.post("entries", move | {"date": "2026-12-07"})
    value(money, "230", "2026-12-20", "New fund")
    change = f"accounts/{account(money, 'New fund')['id']}", {"kind": "savings"}
    if when == "before":
        money.patch(*change)
    money.delete(f"entries/{late['id']}")
    if when == "after":
        money.patch(*change)
    assert set(history(money, "New fund").values()) == {"230.00"}
    older = value(money, "210", "2026-12-10", "New fund")
    assert history(money, "New fund")["2026-12-07"] == "210.00"
    money.post(f"actions/{older['action']}/undo")
    assert set(history(money, "New fund").values()) == {"230.00"}


def test_a_starting_balance_of_tomorrow_stays_in_the_days_before(money):
    """It was given in Dhaka, where it was tomorrow already."""
    move_to(money, "Asia/Dhaka")
    money.post("accounts", {"name": "Savings", "balance": "1000", "as_of": "2026-12-27"})
    spent = {"kind": "expense", "account": "Savings", "amount": "100", "date": "2026-11-07"}
    money.post("entries", spent)

    def november():
        worth = {row["date"]: row["net"] for row in money.get("worth")["rows"]}
        return history(money, "Savings")["2026-11-30"], worth["2026-11-30"]

    assert november() == ("1000.00", "7000.00")
    move_to(money, "America/Vancouver")
    assert november() == ("1000.00", "7000.00")


def test_a_value_that_waits_for_another_kind_of_account_is_its_start(money, monkeypatch):
    """Both arrive at once, and the change of the account is the first to get through."""
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    number, lock = account(money, "New fund")["id"], ledger.lock

    def wait(*books):
        monkeypatch.setattr(ledger, "lock", lock)
        money.patch(f"accounts/{number}", {"kind": "savings"})
        deposit(money, "200", "2026-12-05", "New fund")
        lock(*books)

    monkeypatch.setattr(ledger, "lock", wait)
    money.post(f"accounts/{number}/balance", {"balance": "230", "date": "2026-12-20"})
    assert history(money, "New fund")["2026-12-05"] == "230.00"


@pytest.mark.parametrize("page", ["accounts", "accounts/{}/balances"])
def test_a_deposit_that_arrives_while_a_page_is_read_is_no_growth(money, page):
    """It is recorded right before each query in turn, as another connection could do it."""
    path, ran = page.format(account(money)["id"]), []

    def count(execute, *query):
        ran.append(query)
        return execute(*query)

    with connection.execute_wrapper(count):
        money.get(path)
    for number in range(len(ran)):
        turns = iter(range(len(ran)))

        def interrupt(execute, *query, turns=turns, number=number):
            if next(turns, None) == number:
                deposit(money, "200", "2026-12-05")
            return execute(*query)

        with connection.execute_wrapper(interrupt):
            answer = money.get(path)
        rows = answer.get("rows") or [one for one in answer["accounts"] if one["name"] == "Fund"]
        assert rows[-1]["balance"] == rows[-1]["put_in"], f"before query {number}"


def test_a_lower_value_on_the_day_of_the_start_is_a_loss(money):
    money.post("accounts", {"name": "Typed", "kind": "investment", "balance": "1000"})
    value(money, "950", "2026-12-26", "Typed")
    assert fund(money, "Typed") == ("950.00", "1000.00", "2026-12-26")
    money.post("accounts", {"name": "Given", "kind": "investment"})
    value(money, "1000", "2026-12-20", "Given")
    value(money, "900", "2026-12-20", "Given")
    assert fund(money, "Given") == ("900.00", "1000.00", "2026-12-20")


def test_a_value_stays_true_when_the_account_is_no_investment_any_more(money):
    money.post("accounts", {"name": "New fund", "kind": "investment"})
    deposit(money, "200", "2026-12-05", "New fund")
    value(money, "230", "2026-12-20", "New fund")
    money.patch(f"accounts/{account(money, 'New fund')['id']}", {"kind": "savings"})
    value(money, "300", "2026-12-24", "New fund")
    seen = history(money, "New fund")
    days = ("2026-12-05", "2026-12-20", "2026-12-24")
    assert [seen[day] for day in days] == ["200.00", "230.00", "300.00"]


def test_an_older_value_is_the_start_also_after_a_deposit_when_a_balance_was_typed(money):
    deposit(money, "500", "2026-09-10")
    value(money, "900", "2026-09-20")
    assert fund(money) == ("1000.00", "900.00", "2026-10-01")


def test_what_is_still_to_come_does_not_count_yet(money):
    deposit(money, "500", "2027-01-05")
    path = f"accounts/{account(money, 'Fund')['id']}/balance"
    money.post(path, {"balance": "1100", "date": "2027-01-10"}, status=400)
    assert fund(money) == ("1000.00", "1000.00", "2026-10-01")


def test_a_rate_that_went_away_blocks_nothing(money):
    money.post("accounts", {"name": "US", "currency": "USD"})
    path = f"accounts/{account(money, 'US')['id']}/balance"
    assert money.post(path, {"balance": "7"}, status=400)["field"] == "rate"
    nothing = money.post(path, {"balance": "0"})
    money.post(f"actions/{nothing['action']}/undo")
    spent = {"kind": "expense", "account": "US", "amount": "10", "date": "2026-09-01"}
    first = money.post("entries", spent | {"home_amount": "14"})
    value(money, "100", "2026-11-30", "US")
    money.delete(f"entries/{first['id']}")
    assert account(money, "US")["balance"] == "100.00"
    money.post(path, {"balance": "120", "rate": "1.5"})
    assert account(money, "US")["home_balance"] == "180.00"
