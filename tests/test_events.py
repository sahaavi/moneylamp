import pytest


@pytest.fixture
def trip(freeze_day, api):
    freeze_day(2026, 12, 20)
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "0"})
    values = {"name": "Tofino", "from": "2026-12-04", "to": "2026-12-08", "budget": "900"}
    api.trip = api.post("events", values)

    def spend(amount, **more):
        return api.post(
            "entries", {"date": "2026-12-05", "amount": amount, "account": "Visa"} | more
        )

    api.spend = spend
    return api


def test_an_event_adds_up_its_own_entries(trip):
    trip.spend("210.60", category="Travel", event="tofino")
    trip.spend("10.60", kind="refund", category="Travel", event="Tofino")
    trip.spend("50", category="Eating out", event=trip.trip["id"])
    trip.spend("99", category="Eating out")
    [event] = trip.get("events")["events"]
    assert (event["spent"], event["left"], event["entries"]) == ("250.00", "650.00", 3)
    found = trip.get("entries", event="Tofino")
    assert (len(found["entries"]), found["totals"]["spent"]) == (3, "250.00")
    assert found["entries"][0]["event"] == "Tofino"
    by_category = trip.get("summary", period="2026", event="Tofino")
    assert [(row["name"], row["amount"]) for row in by_category["rows"]] == [
        ("Travel", "200.00"),
        ("Eating out", "50.00"),
    ]
    assert trip.get("summary", period="2026-12")["spent"] == "349.00"


def test_an_event_stays_out_of_the_monthly_plan_unless_told(trip):
    trip.put("plan", {"category": "Eating out", "amount": "100"})
    trip.spend("50", category="Eating out", event="Tofino")
    trip.spend("20", category="Eating out")
    plan = trip.get("plan", month="2026-12")
    assert plan["rows"][0]["spent"] == "20.00"
    assert plan["events"] == [{"name": "Tofino", "spent": "50.00"}]
    assert plan["all_spent"] == "70.00"
    trip.patch(f"events/{trip.trip['id']}", {"in_plan": True})
    plan = trip.get("plan", month="2026-12")
    assert (plan["rows"][0]["spent"], plan["events"], plan["all_spent"]) == ("70.00", [], "70.00")


def test_an_entry_joins_and_leaves_an_event_and_that_can_be_undone(trip):
    entry = trip.spend("50", category="Eating out")["id"]
    joined = trip.patch(f"entries/{entry}", {"event": "Tofino"})
    assert joined["event"] == "Tofino"
    trip.patch(f"entries/{entry}", {"note": "lunch"})
    assert trip.get(f"entries/{entry}")["event"] == "Tofino"
    left = trip.patch(f"entries/{entry}", {"event": None})
    assert "event" not in left
    trip.post(f"actions/{left['action']}/undo")
    assert trip.get(f"entries/{entry}")["event"] == "Tofino"


def test_events_are_changed_and_put_away(trip):
    number = trip.trip["id"]
    changed = trip.patch(f"events/{number}", {"name": "Tofino trip", "budget": None})
    assert (changed["name"], changed["budget"], changed["left"]) == ("Tofino trip", None, None)
    trip.post("events", {"name": "tofino TRIP"}, status=400)
    trip.post("events", {"name": "X", "from": "2026-12-08", "to": "2026-12-01"}, status=400)
    trip.patch(f"events/{number}", {"hidden": True})
    trip.spend("5", event="Tofino trip")
    assert trip.get("events")["events"][0]["hidden"]


def test_events_are_private(trip, make_book, make_api):
    sam = make_api(make_book("Sam").user)
    assert sam.get("events")["events"] == []
    sam.patch(f"events/{trip.trip['id']}", {"name": "Mine"}, status=404)
    sam.post("accounts", {"name": "Cash"})
    values = {"amount": "5", "account": "Cash", "event": trip.trip["id"]}
    assert sam.post("entries", values, status=400)["field"] == "event"


def test_an_agent_logs_for_an_event_and_sets_up_a_plan(trip, make_agent):
    call = make_agent()
    call(
        "save_setup",
        plan=[{"category": "Groceries", "amount": "400"}],
        events=[{"name": "Move", "budget": "2000"}],
    )
    rows = [{"description": "Van", "amount": "80", "category": "Transport", "event": "Move"}]
    call("log_transactions", account="Visa", rows=rows)
    seen = call("get_overview")
    assert seen["plan"] == [{"category": "Groceries", "planned": "400.00", "left": "400.00"}]
    assert seen["events"] == ["Tofino", "Move"]
    assert call("find_transactions", event="Move")["totals"]["spent"] == "80.00"
