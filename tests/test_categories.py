"""Categories, and remembering a correction for next time."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def money(api):
    api.post("accounts", {"name": "Visa", "kind": "card"})
    return api


def spend(api, merchant, status=200, **extra):
    return api.post(
        "entries", {"amount": "10", "account": "Visa", "merchant": merchant} | extra, status=status
    )


def test_one_correction_is_remembered_for_that_shop(money):
    first = spend(money, "SUPERSTORE #1518")
    assert first["category"] is None
    changed = money.patch(f"entries/{first['id']}", {"category": "Groceries"})
    assert changed["remembered"] == {"when": "superstore", "category": "Groceries"}
    assert spend(money, "Superstore 1520")["category"] == "Groceries"
    assert spend(money, "Superstore", category="Gifts")["category"] == "Gifts"
    money.patch(f"entries/{first['id']}", {"category": "Things for the home"})
    assert spend(money, "Superstore 1520")["category"] == "Things for the home"
    assert len(money.get("rules")["rules"]) == 1


def test_without_a_rule_the_last_choice_for_that_shop_is_used(money):
    spend(money, "Luna Kitchen", category="Eating out", date="2026-12-01")
    assert spend(money, "LUNA KITCHEN 0456")["category"] == "Eating out"
    assert spend(money, "Luna Kitchen", kind="refund")["category"] == "Eating out"
    assert spend(money, "Luna Kitchen", kind="income")["category"] is None


def test_the_longest_rule_wins(money):
    money.post("rules", {"when": "uber", "category": "Transport"})
    money.post("rules", {"when": "Uber Eats", "category": "Eating out"})
    assert spend(money, "UBER TRIP 8841")["category"] == "Transport"
    assert spend(money, "UBER EATS 8841")["category"] == "Eating out"
    assert spend(money, "Tuber market")["category"] is None  # whole words only
    rule = money.get("rules")["rules"][0]
    money.delete(f"rules/{rule['id']}")
    assert len(money.get("rules")["rules"]) == 1


def test_categories_can_be_added_renamed_hidden_and_shown(money):
    new = money.post("categories", {"name": "Dog", "group": "Life", "kind": "expense"})
    spend(money, "Paws", category="dog")
    money.patch(f"categories/{new['id']}", {"name": "Pets"})
    assert money.get("entries")["entries"][0]["category"] == "Pets"
    money.patch(f"categories/{new['id']}", {"hidden": True})
    assert "hidden" in spend(money, "Paws", category="Pets", status=400)["message"]
    assert spend(money, "Paws")["category"] is None  # a hidden category is never guessed
    assert money.get("entries")["entries"][-1]["category"] == "Pets"  # old entries keep it
    same = {"name": "GROCERIES", "group": "Food", "kind": "expense"}
    assert money.post("categories", same, status=400)["field"] == "name"


def test_another_person_cannot_use_or_see_my_rules(money, make_book, make_api):
    rule = money.post("rules", {"when": "uber", "category": "Transport"})
    category = money.get("categories")["categories"][0]["id"]
    sam = make_api(make_book("Sam").user)
    assert sam.get("rules")["rules"] == []
    sam.delete(f"rules/{rule['id']}", status=404)
    sam.patch(f"categories/{category}", {"name": "Mine"}, status=404)
