"""The figures on Home, each checked against a separate sum over the listed entries."""

from decimal import Decimal

import pytest


@pytest.fixture
def two_months(freeze_day, api):
    freeze_day(2026, 12, 20)
    api.post("accounts", {"name": "Chequing", "balance": "3000", "as_of": "2026-10-15"})
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "240", "as_of": "2026-10-15"})
    api.post(
        "accounts",
        {
            "name": "Dollars",
            "currency": "USD",
            "balance": "100",
            "rate": "1.40",
            "as_of": "2026-10-15",
        },
    )

    def add(day, amount, **more):
        api.post("entries", {"date": day, "amount": amount, "account": "Visa"} | more)

    add("2026-11-03", "50.10", category="Groceries")
    add("2026-11-28", "20", category="Fun")
    add("2026-12-02", "84.25", category="Groceries")
    add("2026-12-02", "10", category="Fun")
    add("2026-12-09", "4.25", kind="refund", category="Groceries")
    add("2026-12-10", "2000", kind="income", account="Chequing", category="Salary")
    add("2026-12-11", "300", kind="transfer", account="Chequing", to_account="Visa")
    add("2026-12-12", "10", account="Dollars", home_amount="15")
    return api


def spent_by_hand(api, since, until):
    """Straight from the list of entries, without the code under test."""
    found = api.get("entries", since=since, until=until, limit=200)["entries"]
    sign = {"expense": 1, "refund": -1}
    return sum(
        sign.get(entry["kind"], 0) * Decimal(entry.get("home_amount") or entry["amount"])
        for entry in found
    )


def test_spending_by_day_adds_up_to_the_month(two_months):
    days = two_months.get("summary", period="2026-12", by="day", limit=31)
    assert [(row["name"], row["amount"]) for row in days["rows"]] == [
        ("2026-12-02", "94.25"),
        ("2026-12-09", "-4.25"),
        ("2026-12-12", "15.00"),
    ]
    by_hand = spent_by_hand(two_months, "2026-12-01", "2026-12-31")
    assert Decimal(days["spent"]) == by_hand == sum(Decimal(row["amount"]) for row in days["rows"])


def test_the_month_so_far_is_compared_with_the_same_days_before(two_months):
    month = two_months.get("summary", period="2026-12", compare=True)
    assert (month["spent"], month["before"]["spent"]) == ("105.00", "50.10")
    assert month["before"]["to"] == "2026-11-20"


def test_worth_at_the_end_of_each_month_and_today(two_months):
    worth = two_months.get("worth", months=6)
    assert [(row["date"], row["net"]) for row in worth["rows"]] == [
        ("2026-10-31", "2900.00"),  # 3000 - 240 + 100 * 1.40
        ("2026-11-30", "2829.90"),  # - 50.10 - 20
        ("2026-12-20", "4734.90"),  # - 94.25 + 4.25 + 2000 - 15 + 90 dollars now at 1.50, not 1.40
    ]
    assert worth["rows"][-1]["net"] == two_months.get("accounts")["totals"]["net"]
    assert [row["date"] for row in two_months.get("worth", months=2)["rows"]] == [
        "2026-11-30",
        "2026-12-20",
    ]


def test_an_empty_book_is_worth_nothing_yet(freeze_day, api):
    freeze_day(2026, 12, 20)
    assert api.get("worth")["rows"] == []
    assert api.get("summary")["spent"] == "0.00"
    api.get("summary", period="December", status=400)


def test_the_balance_of_one_account_by_day(two_months):
    visa = two_months.get("accounts")["accounts"][1]
    rows = two_months.get(f"accounts/{visa['id']}/balances", days=20)["rows"]
    by_day = {row["date"]: row["balance"] for row in rows}
    assert len(rows) == 20
    assert by_day["2026-12-01"] == "310.10"
    assert by_day["2026-12-02"] == "404.35"
    assert by_day["2026-12-11"] == "100.10"
    assert rows[-1] == {"date": "2026-12-20", "balance": visa["balance"]}
    assert len(two_months.get(f"accounts/{visa['id']}/balances")["rows"]) == 67


@pytest.mark.django_db
def test_every_row_of_a_summary_leads_to_its_entries(two_months, api):
    """The figure in Insights and the list behind it are the same, also without a name."""
    api.post("entries", {"account": "Visa", "amount": "7", "date": "2026-12-03"})
    api.post(
        "entries", {"account": "Visa", "amount": "9", "merchant": "Cafe", "date": "2026-12-04"}
    )
    month = {"since": "2026-12-01", "until": "2026-12-31"}
    for by, name in (("merchant", "shop"), ("category", "category")):
        rows = api.get("summary", period="2026-12", by=by)["rows"]
        assert len(rows) > 1
        for row in rows:
            only = {name: "none" if row.get("group") == "" else row["name"]}
            assert api.get("entries", **month, **only)["totals"]["spent"] == row["amount"]
