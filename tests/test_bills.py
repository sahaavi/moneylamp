"""Bills are found by rhythm and price. The people and shops here are made up."""

import random
from datetime import date, timedelta

import pytest

from moneylamp.book.batches import BatchInput, log
from moneylamp.book.bills import Payment, find, list_bills, next_day
from moneylamp.book.models import Book

NOW = date(2026, 12, 26)


def monthly(dice, months, price, *, varies=0.0, off=0):
    day = dice.randint(1, 25)
    for back in range(months):
        year, month = divmod(NOW.year * 12 + NOW.month - 1 - back, 12)
        when = date(year, month + 1, day)
        when += timedelta(days={5: 2, 6: 1}.get(when.weekday(), 0) + dice.randint(-off, off))
        yield Payment(when, round(price * (1 + dice.gauss(0, varies))))


def now_and_then(dice, months, times, price, spread):
    for _ in range(round(times * months)):
        when = NOW - timedelta(days=dice.randrange(months * 30))
        yield Payment(when, max(100, round(dice.lognormvariate(0, spread) * price)))


def person(seed, months):
    """Shop: its payments, and whether it is a bill."""
    dice = random.Random(seed)
    shops = {
        "rent": (monthly(dice, months, 150000), True),
        "phone": (monthly(dice, months, 5500, varies=0.02), True),
        "internet": (monthly(dice, months, 8000), True),
        "power": (monthly(dice, months, 9000, varies=0.12, off=2), True),
        "films": (monthly(dice, months, 1500), True),
        "music": (monthly(dice, months, 1099), True),
        "club": (monthly(dice, months, 4200, off=1), True),
        "groceries": (now_and_then(dice, months, 6, 6000, 0.5), False),
        "coffee": (now_and_then(dice, months, 8, 450, 0.2), False),
        "clothes": (now_and_then(dice, months, 1.5, 6000, 0.7), False),
        "noodles": (now_and_then(dice, months, 1, 2500, 0.4), False),
        "gas": (now_and_then(dice, months, 3, 4800, 0.15), False),
    }
    return {
        shop: (sorted((p for p in rows if p.day <= NOW), key=lambda p: p.day), is_bill)
        for shop, (rows, is_bill) in shops.items()
    }


def test_nine_of_ten_monthly_bills_are_found_after_three_months():
    right = wrong = bills = 0
    for seed in range(100):
        for payments, is_bill in person(seed, 4).values():
            said = bool(payments) and find(payments) is not None
            bills += is_bill
            right += said and is_bill
            wrong += said and not is_bill
    assert right / bills > 0.9
    assert right / (right + wrong) > 0.9


@pytest.mark.parametrize(
    ("gap", "count", "every"),
    [(7, 5, "week"), (14, 5, "2 weeks"), (91, 3, "quarter"), (365, 2, "year"), (50, 5, None)],
)
def test_other_rhythms(gap, count, every):
    days = [NOW - timedelta(days=gap * back) for back in reversed(range(count))]
    found = find([Payment(day, 2000) for day in days])
    assert (found and found[0]) == every


def test_a_membership_at_a_shop_for_other_things():
    dice = random.Random(3)
    member = list(monthly(dice, 5, 999))
    rows = sorted([*member, *now_and_then(dice, 5, 3, 4000, 0.8)], key=lambda p: p.day)
    every, same = find(rows)
    assert (every, {payment.amount for payment in same}) == ("month", {999})


def test_the_next_day_stays_in_the_month():
    assert next_day("month", date(2027, 1, 31)) == date(2027, 2, 28)
    assert next_day("quarter", date(2026, 11, 30)) == date(2027, 2, 28)
    assert next_day("year", date(2028, 2, 29)) == date(2029, 2, 28)
    assert next_day("2 weeks", date(2026, 12, 20)) == date(2027, 1, 3)


@pytest.fixture
def money(api):
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "0", "as_of": "2026-08-01"})
    for month in (9, 10, 11, 12):
        price = "19.99" if month == 12 else "17.36"
        spend(api, "Vidstream", price, f"2026-{month:02}-07", "Subscriptions")
        spend(api, "Oak Street Grocer", "200", f"2026-{month:02}-11", "Groceries")
    return api


def spend(api, shop, amount, day, category, **more):
    entry = {"kind": "expense", "account": "Visa", "merchant": shop, "amount": amount, "date": day}
    return api.post("entries", entry | {"category": category} | more)


def names(rows):
    return [row["name"] for row in rows]


def test_the_person_says_what_is_a_bill(money):
    seen = money.get("bills")
    assert (names(seen["bills"]), names(seen["found"])) == ([], ["Vidstream", "Oak Street Grocer"])
    film = seen["found"][0]
    assert (film["amount"], film["before"], film["next"]) == ("19.99", "17.36", "2027-01-07")
    money.put("bills", {"shop": film["shop"], "every": film["every"]})
    money.put("bills", {"shop": "OAK STREET GROCER 118", "every": "never"})
    seen = money.get("bills")
    assert (names(seen["bills"]), seen["found"], seen["monthly"]) == (["Vidstream"], [], "19.99")
    money.put("bills", {"shop": film["shop"], "every": None})
    assert money.get("bills")["monthly"] == "0.00"
    assert money.put("bills", {"shop": "Nobody", "every": "month"}, status=400)["field"] == "shop"


def test_a_bill_that_stopped_says_so_and_costs_nothing(money, book, freeze_day):
    money.put("bills", {"shop": "vidstream", "every": "month"})
    freeze_day(2027, 2, 20)
    seen = list_bills(book)
    assert (seen["bills"][0]["next"], seen["bills"][0]["last"]) == (None, "2026-12-07")
    assert (seen["monthly"], seen["found"]) == ("0.00", [])


def test_worth_a_look_shows_two_things_at_most(money):
    assert money.get("look", month="2026-10") == {"months_used": 1, "currency": "CAD", "cards": []}
    seen = money.get("look")
    film = {"kind": "bill", "name": "Vidstream", "amount": "19.99", "usual": "17.36"}
    assert (seen["months_used"], seen["cards"]) == (3, [film])
    spend(money, "Harvest Foods", "150", "2026-12-20", "Groceries")
    more = {"kind": "category", "name": "Groceries", "amount": "350.00", "usual": "200.00"}
    assert money.get("look")["cards"] == [film, more]
    spend(money, "Canoe Club", "900", "2026-12-21", "Fun")
    assert money.get("look")["cards"] == [
        film,
        {"kind": "category", "name": "Fun", "amount": "900.00", "usual": "0.00"},
    ]


def test_a_trip_and_a_first_month_are_nothing_unusual(money):
    money.post("events", {"name": "Tofino", "budget": "700"})
    spend(money, "Driftwood Inn", "600", "2026-12-20", "Travel", event="Tofino")
    assert [card["kind"] for card in money.get("look")["cards"]] == ["bill"]


def test_the_largest_purchase_in_its_category(money):
    for month in (9, 10, 11):
        for day, amount in ((3, "20"), (17, "45")):
            spend(money, "Luna Kitchen", amount, f"2026-{month:02}-{day:02}", "Eating out")
    dinner = spend(money, "Salt Spoon", "180", "2026-12-20", "Eating out")
    card = money.get("look")["cards"][1]
    assert (card["kind"], card["name"], card["entry"]) == ("purchase", "Salt Spoon", dinner["id"])
    assert (card["amount"], card["usual"]) == ("180.00", "45.00")


def test_a_shop_has_one_bill_in_one_currency(money):
    money.post("accounts", {"name": "US", "currency": "USD", "rate": "1.4"})
    spend(money, "Vidstream", "400", "2026-12-20", "Fun", account="US")
    money.put("bills", {"shop": "Vidstream", "every": "month"})
    seen = money.get("bills")
    assert [(bill["amount"], bill["currency"]) for bill in seen["bills"]] == [("19.99", "CAD")]
    assert seen["monthly"] == "19.99"


def test_a_bill_in_another_currency_needs_no_rate_of_its_own(money):
    money.post("accounts", {"name": "US", "currency": "USD"})
    first = spend(money, "Other", "10", "2026-09-01", "Fun", account="US", home_amount="14")
    for month in (10, 11, 12):
        spend(money, "Cloud Box", "9", f"2026-{month}-05", "Subscriptions", account="US")
    money.put("bills", {"shop": "Cloud Box", "every": "month"})
    money.delete(f"entries/{first['id']}")
    assert money.get("bills")["monthly"] == "12.60"


def test_a_new_price_at_a_shop_for_other_things_too(money):
    for month in (8, 9, 10, 11):
        spend(money, "Hill Gym", "30", f"2026-{month:02}-20", "Health")
    for day, amount in (("2026-09-03", "80"), ("2026-10-09", "7"), ("2026-11-28", "140")):
        spend(money, "Hill Gym", amount, day, "Health")
    spend(money, "Hill Gym", "35", "2026-12-20", "Health")
    gym = next(bill for bill in money.get("bills")["found"] if bill["name"] == "Hill Gym")
    assert (gym["amount"], gym["before"], gym["next"]) == ("35.00", "30.00", "2027-01-20")


def test_a_purchase_only_the_bank_named_leads_to_its_own_list(money):
    for month in (9, 10, 11):
        for day in (3, 17):
            spend(money, "Tidal Clothing", "50", f"2026-{month:02}-{day:02}", "Clothes")
    rows = [
        {"date": "2026-12-02", "amount": "900", "description": "TAILOR 12", "category": "Clothes"}
    ]
    log(Book.objects.get(), BatchInput(account="Visa", rows=rows), by="Claude")
    card = next(card for card in money.get("look")["cards"] if card["kind"] == "purchase")
    assert card["name"] == "TAILOR 12"
    assert money.get("entries", shop=card["name"])["entries"][0]["amount"] == "900.00"


def test_what_was_refunded_is_not_worth_a_look(money):
    for month in (9, 10, 11):
        for day in (3, 17):
            spend(money, "Tidal Clothing", "50", f"2026-{month:02}-{day:02}", "Clothes")
    spend(money, "Tailor", "900", "2026-12-02", "Clothes")
    assert money.get("look")["cards"][1]["name"] == "Tailor"
    spend(money, "Tailor", "900", "2026-12-04", "Clothes", kind="refund")
    assert [card["kind"] for card in money.get("look")["cards"]] == ["bill"]
