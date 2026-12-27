import pytest


@pytest.fixture
def december(freeze_day, api):
    freeze_day(2026, 12, 20)
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "0"})

    def spend(day, amount, category=None, **more):
        values = {"date": day, "amount": amount, "account": "Visa"}
        return api.post("entries", values | ({"category": category} if category else {}) | more)

    api.spend = spend
    return api


def row(api, category, month="2026-12"):
    rows = api.get("plan", month=month)["rows"]
    return next((row for row in rows if row["category"] == category), None)


def test_one_plan_and_one_meaning_of_spent(december):
    december.put("plan", {"category": "Groceries", "amount": "400"})
    december.put("plan", {"category": "Fun", "amount": "50.50"})
    december.spend("2026-12-03", "120.25", "Groceries")
    december.spend("2026-12-04", "20.25", "Groceries", kind="refund")
    december.spend("2026-12-05", "60.50", "Fun")
    december.spend("2026-12-06", "33", "Travel")
    december.spend("2026-12-07", "7")
    plan = december.get("plan", month="2026-12")
    assert plan["rows"] == [
        {"category": "Groceries", "amount": "400.00", "carry": False, "carried": "0.00",
         "spent": "100.00", "left": "300.00"},
        {"category": "Fun", "amount": "50.50", "carry": False, "carried": "0.00",
         "spent": "60.50", "left": "-10.00"},
    ]  # fmt: skip
    assert plan["outside"] == [
        {"name": "Travel", "spent": "33.00"},
        {"name": "No category", "spent": "7.00"},
    ]
    assert (plan["planned"], plan["spent"], plan["left"]) == ("450.50", "160.50", "290.00")
    assert plan["all_spent"] == "200.50" == december.get("summary", period="2026-12")["spent"]


def test_a_plan_holds_from_its_month_on(december):
    december.put("plan", {"category": "Groceries", "amount": "300", "month": "2026-10"})
    december.put("plan", {"category": "Groceries", "amount": "400", "month": "2026-12"})
    amounts = [
        (row(december, "Groceries", month) or {}).get("amount")
        for month in ("2026-09", "2026-10", "2026-11", "2026-12", "2027-01")
    ]
    assert amounts == [None, "300.00", "300.00", "400.00", "400.00"]
    december.put("plan", {"category": "Groceries", "amount": None, "month": "2026-12"})
    assert row(december, "Groceries") is None
    assert row(december, "Groceries", "2026-11")["amount"] == "300.00"


def test_only_this_month_leaves_the_next_ones_alone(december):
    december.put("plan", {"category": "Gifts", "amount": "40", "month": "2026-10"})
    december.put("plan", {"category": "Gifts", "amount": "200", "only_month": True})
    december.put("plan", {"category": "Fun", "amount": "80", "only_month": True})
    assert row(december, "Gifts")["amount"] == "200.00"
    assert row(december, "Gifts", "2027-01")["amount"] == "40.00"
    assert row(december, "Fun")["amount"] == "80.00"
    assert row(december, "Fun", "2027-01") is None


def test_what_is_left_or_missing_moves_on_when_asked(december):
    values = {"category": "Clothes", "amount": "100", "carry": True, "month": "2026-10"}
    december.put("plan", values)
    december.spend("2026-10-05", "30", "Clothes")
    december.spend("2026-11-05", "190", "Clothes")
    december.spend("2026-12-05", "15", "Clothes")
    november, now = row(december, "Clothes", "2026-11"), row(december, "Clothes")
    assert (november["carried"], november["left"]) == ("70.00", "-20.00")
    assert (now["carried"], now["left"]) == ("-20.00", "65.00")
    december.put("plan", {"category": "Clothes", "amount": "100", "carry": False})
    assert row(december, "Clothes")["carried"] == "0.00"
    assert row(december, "Clothes", "2026-11")["carried"] == "70.00"


def test_a_late_entry_moves_the_months_after_it(december):
    december.put("plan", {"category": "Fun", "amount": "50", "carry": True, "month": "2026-11"})
    assert row(december, "Fun")["carried"] == "50.00"
    december.spend("2026-11-30", "20", "Fun")
    assert row(december, "Fun")["carried"] == "30.00"


@pytest.mark.parametrize(
    ("values", "field"),
    [
        ({"category": "Salary", "amount": "5"}, "category"),
        ({"category": "Fun", "amount": "-5"}, "amount"),
        ({"category": "Fun", "amount": "5", "month": "December"}, "month"),
        ({"category": "Rockets", "amount": "5"}, "category"),
    ],
)
def test_mistakes_in_a_plan_are_explained(december, values, field):
    assert december.put("plan", values, status=400)["field"] == field


def test_nobody_sees_the_plan_of_somebody_else(december, make_book, make_api):
    december.put("plan", {"category": "Fun", "amount": "50"})
    sam = make_api(make_book("Sam").user)
    assert sam.get("plan")["rows"] == []


def test_a_first_plan_comes_from_the_months_before(december):
    december.post("plan/start", status=400)
    for month, rent, food in (("10", "1450", "310"), ("11", "1450", "401.30")):
        december.spend(f"2026-{month}-01", rent, "Rent or mortgage")
        december.spend(f"2026-{month}-09", food, "Groceries")
    december.spend("2026-11-20", "30", "Fun")
    december.put("plan", {"category": "Fun", "amount": "25"})
    rows = december.post("plan/start")["rows"]
    assert [(row["category"], row["amount"]) for row in rows] == [
        ("Rent or mortgage", "1450.00"),
        ("Groceries", "360.00"),
        ("Fun", "25.00"),
    ]


def test_a_change_of_the_plan_can_be_taken_back(december):
    """Also what was planned for the months after it."""
    december.put("plan", {"category": "Gifts", "amount": "40", "month": "2026-10"})
    december.put("plan", {"category": "Gifts", "amount": "200", "only_month": True, "carry": True})

    def gifts():
        months = ("2026-11", "2026-12", "2027-01")
        plans = [december.get("plan", month=month)["rows"] for month in months]
        return [(row["amount"], row["carry"]) for rows in plans for row in rows]

    before = gifts()
    assert before == [("40.00", False), ("200.00", True), ("40.00", False)]
    for change in ({"amount": None}, {"amount": "10"}, {"amount": None, "only_month": True}):
        undo = december.put("plan", {"category": "Gifts", **change})["undo"]
        assert gifts() != before
        december.post("plan/undo", undo)
        assert gifts() == before
