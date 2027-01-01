"""Splitting costs: every book stays right, and nobody sees or changes another one's accounts."""

import json
import random

import pytest

from moneylamp.book.accounts import AccountInput, create_account, raw_balance
from moneylamp.book.batches import BatchInput, log
from moneylamp.book.copies import Shared, balance
from moneylamp.book.ledger import drafts_of
from moneylamp.book.models import Account, Entry, HeldRow, Member
from moneylamp.book.money import show

pytestmark = pytest.mark.django_db


@pytest.fixture
def flat(book, make_book, make_api):
    """Robin and Sam have joined, Mia is only a name. Each has a chequing account."""

    class Flat:
        robin, sam = make_api(book.user), None

    sam = make_book("Sam")
    Flat.sam = make_api(sam.user)
    for one in (book, sam):
        data = AccountInput(name="Chequing", balance="5000.00", as_of="2026-01-01")
        create_account(one, data, by=one.name)
    made = Flat.robin.post("groups", {"name": "Flat", "people": ["Sam", "Mia"]})
    Flat.id, Flat.people = made["id"], {person["name"]: person["id"] for person in made["people"]}
    join(Flat.robin, Flat.sam, made["id"], Flat.people["Sam"])
    return Flat


def join(host, guest, group, person):
    link = host.post(f"groups/{group}/people/{person}/invite")["link"]
    guest.post("invites/accept", {"token": link.split("#invite=")[1]})
    assert guest.get("me")["invitation"]["from"] == "Robin"
    return guest.post("groups/join", {})["id"]


def add(api, amount, *, status=200, **values):
    typed = {"amount": amount, "merchant": "Rent", "date": "2026-02-01", "split": {}} | values
    if "paid_by" not in (typed["split"] or {}):
        typed = {"account": "Chequing"} | typed
    return api.post("entries", typed, status=status)


def owed(api, number=0):
    people = api.get("groups")["groups"][number]["people"]
    return {person["name"]: person["balance"] for person in people}


def chequing(api):
    accounts = api.get("accounts")["accounts"]
    return next(account["balance"] for account in accounts if account["name"] == "Chequing")


def spent(api, **query):
    return api.get("summary", period="2026-02", **query)["spent"]


def all_even():
    """What each book says about a group is what the group says, but for open questions."""
    for member in Member.objects.exclude(account=None).select_related("account__book"):
        waiting = 0
        for item in HeldRow.objects.filter(book=member.account.book, skipped=False):
            entry = item.shared
            if entry and entry.group_id == member.group_id:
                waiting += Shared(entry, drafts_of([entry])[entry.pk], member).lent
        assert raw_balance(member.account) + waiting == balance(member), member
    for group in {member.group_id for member in Member.objects.all()}:
        assert sum(balance(member) for member in Member.objects.filter(group=group)) == 0


def test_rent_split_three_ways(flat):
    entry = add(flat.robin, "1800.00", category="Rent or mortgage")
    assert owed(flat.robin) == {"Robin": "1200.00", "Sam": "-600.00", "Mia": "-600.00"}
    assert (entry["amount"], entry["lines"][0]["amount"]) == ("1800.00", "600.00")
    assert entry["split"]["shares"][1] == {"name": "Sam", "amount": "600.00", "weight": 1}
    assert (chequing(flat.robin), spent(flat.robin)) == ("3200.00", "600.00")
    # Sam's own accounts did not move, but Sam did spend 600 and owes it.
    assert (chequing(flat.sam), spent(flat.sam)) == ("5000.00", "600.00")
    assert flat.sam.get("summary", period="2026-02")["rows"][0]["name"] == "Rent or mortgage"
    assert flat.sam.get("accounts")["totals"]["net"] == "4400.00"
    assert flat.robin.get("accounts")["totals"]["net"] == "4400.00"
    all_even()


def test_cents_never_get_lost(flat):
    entry = add(flat.robin, "100.00")
    assert [share["amount"] for share in entry["split"]["shares"]] == ["33.34", "33.33", "33.33"]
    assert owed(flat.robin) == {"Robin": "66.66", "Sam": "-33.33", "Mia": "-33.33"}
    # A corrected amount is split the same way again, not in the ratio of the old cents.
    entry = flat.robin.patch(f"entries/{entry['id']}", {"amount": "1800.00"})
    assert {share["amount"] for share in entry["split"]["shares"]} == {"600.00"}
    assert spent(flat.sam) == "600.00"
    all_even()


@pytest.mark.parametrize(
    ("split", "shares"),
    [
        ({"parts": {"me": "2", "Sam": "1"}}, {"me": "60.00", "Sam": "30.00"}),
        ({"parts": {"me": "1.5", "sam": "1", "Mia": "0.5"}}, {"me": "45.00", "Mia": "15.00"}),
        ({"percent": {"Robin": "50", "Sam": "25%", "Mia": "25"}}, {"me": "45.00", "Sam": "22.50"}),
        ({"amounts": {"Sam": "90.00"}}, {"Sam": "90.00"}),
        ({"paid_by": "Mia", "amounts": {"me": "10", "Mia": "80"}}, {"me": "10.00", "Mia": "80.00"}),
    ],
)
def test_unequal_splits(flat, split, shares):
    entry = add(flat.robin, "90.00", split=split)
    found = {share["name"]: share["amount"] for share in entry["split"]["shares"]}
    assert shares.items() <= found.items()
    mine = found.get("me", "0.00")
    assert entry["lines"][0]["amount"] == mine == spent(flat.robin)
    all_even()


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"split": {"percent": {"me": "50", "Sam": "40"}}}, "add up to 100"),
        ({"split": {"amounts": {"me": "50", "Sam": "30"}}}, "add up to 90.00"),
        ({"split": {"parts": {"Sam": "x"}}}, "not a number"),
        ({"split": {"parts": {"Sam": "-1", "me": "2"}}}, "cannot be a part"),
        ({"split": {"parts": {"Alex": "1", "me": "1"}}}, "Did you mean"),
        ({"split": {"parts": {"me": "1", "Robin": "1"}}}, "once"),
        ({"split": {"parts": {"me": "1"}}}, "Nobody else"),
        ({"split": {"parts": {"me": "0"}}}, "who owes"),
        ({"split": {"parts": {"me": "1"}, "percent": {"me": "100"}}}, "only one"),
        ({"split": {"paid_by": "Mia", "parts": {"Mia": "1", "Sam": "1"}}}, "no part"),
        ({"split": {"paid_by": "Mia"}, "account": "Chequing"}, "leave out your account"),
        ({"split": {"group": "Chequing"}}, "not a group"),
        ({"kind": "income"}, "Only spending"),
        ({"kind": "transfer", "to_account": "Flat"}, "not split"),
        ({"split": None, "account": "Flat"}, "is a group"),
        ({"split": None, "person": "Sam"}, "with a person"),
        ({"lines": [{"category": "Fun", "amount": "90.00"}]}, "not both"),
    ],
)
def test_mistakes_say_how_to_fix_them(flat, values, message):
    assert message in add(flat.robin, "90.00", status=400, **values)["message"]
    assert not Entry.objects.filter(group__isnull=False).exists()


def test_the_others_follow_a_change_a_deletion_and_an_undo(flat):
    entry = add(flat.robin, "90.00", merchant="Dinner", split={"parts": {"me": "1", "Sam": "2"}})
    mine = flat.sam.get("entries")["entries"][0]
    assert (mine["merchant"], mine["account"], mine["amount"]) == ("Dinner", "Flat", "60.00")
    flat.sam.patch(f"entries/{mine['id']}", {"category": "Eating out", "note": "with Mia"})
    changed = flat.robin.patch(f"entries/{entry['id']}", {"amount": "30", "date": "2026-02-03"})
    now = flat.sam.get(f"entries/{mine['id']}")
    kept = (now["amount"], now["date"], now["category"], now["note"])
    assert kept == ("20.00", "2026-02-03", "Eating out", "with Mia")
    all_even()
    gone = flat.robin.delete(f"entries/{entry['id']}")
    assert (spent(flat.sam), owed(flat.sam)["Sam"]) == ("0.00", "0.00")
    flat.robin.post(f"actions/{gone['action']}/undo")
    back = flat.sam.get("entries")["entries"][0]
    assert (back["amount"], back["category"], back["note"]) == ("20.00", "Eating out", "with Mia")
    flat.robin.post(f"actions/{changed['action']}/undo", status=200)
    assert spent(flat.sam) == "60.00"
    # Not shared after all.
    flat.robin.patch(f"entries/{entry['id']}", {"split": None})
    assert (spent(flat.robin), spent(flat.sam)) == ("90.00", "0.00")
    all_even()


def test_nobody_changes_what_another_one_recorded(flat):
    add(flat.robin, "90.00")
    copy = flat.sam.get("entries")["entries"][0]
    path = f"entries/{copy['id']}"
    for change in ({"amount": "1"}, {"split": None}, {"merchant": "X"}, {"kind": "income"}):
        assert flat.sam.patch(path, change, status=409)["code"] == "recorded_by_other"
    flat.sam.delete(path, status=409)
    action = flat.sam.get(f"{path}/history")["history"][0]["action"]
    flat.sam.post(f"actions/{action}/undo", status=409)
    # The same entry in the book of the author is out of reach altogether.
    original = flat.robin.get("entries")["entries"][0]["id"]
    flat.sam.get(f"entries/{original}", status=404)
    flat.sam.patch(f"entries/{original}", {"amount": "1"}, status=404)
    all_even()


def test_settling_up_waits_for_the_account_of_the_other_one(flat):
    add(flat.robin, "90.00")
    paid = flat.sam.post("groups/settle", {"person": "Robin", "account": "Chequing"})
    assert (paid["kind"], paid["amount"], paid["to_account"]) == ("transfer", "30.00", "Flat")
    assert owed(flat.robin) == {"Robin": "30.00", "Sam": "0.00", "Mia": "-30.00"}
    assert (chequing(flat.sam), chequing(flat.robin)) == ("4970.00", "4910.00")
    (question,) = flat.robin.get("checks")["checks"]
    assert question["ask"] == "Sam paid you 30.00. Which account did it go to?"
    assert (question["account"], question["currency"], question["match"]) == (None, "CAD", None)
    answer = {"ids": [question["id"]], "answer": "record"}
    assert flat.robin.post("checks/answer", answer, status=400)["field"] == "account"
    flat.robin.post("checks/answer", answer | {"changes": {"account": "Flat"}}, status=400)
    # Robin cannot record it a second time instead.
    again = {"person": "Sam", "amount": "30", "direction": "they_paid", "account": "Chequing"}
    assert "To check" in flat.robin.post("groups/settle", again, status=409)["message"]
    done = flat.robin.post("checks/answer", answer | {"changes": {"account": "Chequing"}})
    assert (chequing(flat.robin), flat.robin.get("checks")["checks"]) == ("4940.00", [])
    assert spent(flat.robin) == spent(flat.sam) == "30.00"
    assert flat.robin.get("summary", period="2026-02")["income"] == "0.00"
    all_even()
    # Now it is on an account of Robin, so Sam cannot change or delete it any more.
    flat.sam.patch(f"entries/{paid['id']}", {"amount": "20"}, status=409)
    flat.sam.delete(f"entries/{paid['id']}", status=409)
    flat.robin.post(f"actions/{done['action']}/undo")
    assert len(flat.robin.get("checks")["checks"]) == 1
    flat.sam.delete(f"entries/{paid['id']}")
    assert flat.robin.get("checks")["checks"] == []
    all_even()


def test_part_payments_and_the_other_way_round(flat):
    add(flat.robin, "90.00")
    pay = {"person": "Mia", "account": "Chequing"}
    flat.robin.post("groups/settle", pay | {"amount": "10"})
    assert owed(flat.robin)["Mia"] == "-20.00"
    flat.robin.post("groups/settle", pay)
    assert owed(flat.robin)["Mia"] == "0.00"
    assert flat.robin.post("groups/settle", pay, status=400)["code"] == "nothing_to_do"
    flat.robin.post("groups/settle", pay | {"amount": "5", "direction": "i_paid"})
    assert (owed(flat.robin)["Mia"], chequing(flat.robin)) == ("-5.00", "4935.00")
    all_even()


def ask(api):
    (question,) = api.get("checks")["checks"]
    return question


def answer(api, question, *, status=200, same=None, **changes):
    body = {"ids": [question["id"]], "answer": "record", "changes": changes, "same": same}
    return api.post("checks/answer", body, status=status)


def test_an_entry_that_is_there_already_can_be_the_answer(flat):
    """Robin's bank shows Sam's payment as income before Sam records it."""
    add(flat.robin, "90.00")
    bank = {"amount": "30.00", "kind": "income", "merchant": "E-transfer 118", "note": "thanks"}
    old = add(flat.robin, **bank, split=None, category="Other income", date="2026-02-07")
    flat.sam.post("groups/settle", {"account": "Chequing", "date": "2026-02-10"} | SAM_TO_ROBIN)
    question = ask(flat.robin)
    assert question["match"]["merchant"] == "E-transfer 118"
    done = answer(flat.robin, question, same=old["id"])
    now = flat.robin.get(f"entries/{old['id']}")
    assert (now["kind"], now["account"], now["note"]) == ("transfer", "Flat", "thanks")
    assert chequing(flat.robin) == "4940.00"
    all_even()
    flat.robin.post(f"actions/{done['action']}/undo")
    assert flat.robin.get(f"entries/{old['id']}")["kind"] == "income"
    assert ask(flat.robin)["match"]
    all_even()


SAM_TO_ROBIN = {"person": "Robin", "amount": "30.00", "direction": "i_paid"}


def test_an_answer_never_touches_another_entry(flat):
    """The same amount on the same account can be something else altogether."""
    flat.sam.post("accounts", {"name": "Savings"})
    move = {"kind": "transfer", "to_account": "Savings", "split": None}
    add(flat.sam, "30.00", **move)
    groceries = add(flat.sam, "30.00", merchant="Superstore", split=None, category="Groceries")
    pay = {"person": "Sam", "amount": "30.00", "direction": "they_paid", "date": "2026-02-01"}
    flat.robin.post("groups/settle", pay | {"account": "Chequing"})
    question = ask(flat.sam)
    assert question["match"]["merchant"] == "Superstore"  # shown, never used by itself
    transfer = flat.sam.get("entries", kind="transfer")["entries"][0]["id"]
    assert "not the same" in answer(flat.sam, question, same=transfer, status=400)["message"]
    answer(flat.sam, question, account="Chequing")
    assert chequing(flat.sam) == "4910.00"
    assert flat.sam.get(f"entries/{groceries['id']}")["merchant"] == "Superstore"
    savings = {a["name"]: a["balance"] for a in flat.sam.get("accounts")["accounts"]}["Savings"]
    assert savings == "30.00"
    all_even()


@pytest.mark.parametrize(
    "row",
    [
        {"description": "VISA PAYMENT", "kind": "transfer", "to_account": "Visa"},
        {"description": "SUPERSTORE 118"},
        {"description": "E-TRANSFER SAM", "sure": False, "question": "What was it for?"},
        {"description": "E-TRANSFER SAM", "if_duplicate": "keep"},
    ],
)
def test_a_statement_row_that_may_be_something_else_is_no_answer(flat, make_agent, row):
    flat.robin.post("accounts", {"name": "Visa", "kind": "card", "balance": "100"})
    pay = {"person": "Robin", "amount": "30.00", "direction": "they_paid", "date": "2026-02-01"}
    flat.sam.post("groups/settle", pay | {"account": "Chequing"})
    rows = [{"date": "2026-02-02", "amount": "30.00"} | row]
    logged = make_agent()("log_transactions", account="Chequing", rows=rows)
    assert "matched" not in logged
    assert "account" in {check["why"] for check in flat.robin.get("checks")["checks"]}


def test_the_same_payment_is_not_recorded_by_both(flat, make_agent):
    add(flat.robin, "90.00")
    flat.sam.post("groups/settle", {"account": "Chequing", "date": "2026-02-10"} | SAM_TO_ROBIN)
    again = {"kind": "transfer", "account": "Flat", "to_account": "Chequing", "person": "Sam"}
    again |= {"split": None, "date": "2026-02-11"}
    assert add(flat.robin, "30.00", status=409, **again)["code"] == "already_there"
    income = add(flat.robin, "30.00", kind="income", split=None, date="2026-02-11")
    assert flat.robin.patch(f"entries/{income['id']}", again, status=409)["code"] == "already_there"
    flat.robin.delete(f"entries/{income['id']}")
    # An agent that knows what the row is answers the question with it.
    row = {"date": "2026-02-11", "description": "E-TRANSFER 7", "amount": "30.00"}
    row |= {"kind": "transfer", "from_account": "Flat", "person": "Sam"}
    logged = make_agent()("log_transactions", account="Chequing", rows=[row])
    assert (logged["recorded"], len(logged["matched"])) == (1, 1)
    assert owed(flat.robin) == {"Robin": "30.00", "Sam": "0.00", "Mia": "-30.00"}
    assert flat.robin.get("checks")["checks"] == []
    all_even()


def test_both_log_the_dinner_that_robin_paid(flat, make_agent):
    add(flat.sam, "60.00", merchant="Lemon Tree", split={"paid_by": "Robin"}, date="2026-02-03")
    row = {"date": "2026-02-04", "description": "LEMON TREE 0118", "amount": "60.00"}
    row |= {"category": "Eating out"}
    logged = make_agent()("log_transactions", account="Chequing", rows=[row])
    assert logged["matched"] == [{"ref": "1", "with": "You paid 60.00 for Lemon Tree, in Flat"}]
    assert (spent(flat.robin), chequing(flat.robin)) == ("20.00", "4940.00")
    assert flat.robin.get("entries")["entries"][0]["category"] == "Eating out"
    all_even()


def test_a_statement_row_answers_the_question(flat, make_agent):
    add(flat.robin, "90.00", date="2026-02-01")
    pay = {"person": "Robin", "account": "Chequing", "date": "2026-02-10"}
    flat.sam.post("groups/settle", pay)
    agent = make_agent()
    assert agent("get_overview")["to_check"]["rows"][0]["why"] == "account"
    row = {"date": "2026-02-12", "description": "E-TRANSFER 118 SAM", "amount": "30.00"}
    rows = [row | {"kind": "income"}]
    logged = agent("log_transactions", account="Chequing", rows=rows)
    assert logged["matched"] == [{"ref": "1", "with": "Sam paid you 30.00"}]
    assert (logged["balance"]["balance"], logged["recorded"]) == ("4940.00", 1)
    (entry,) = agent("find_transactions", kind="transfer")["transactions"]
    assert entry["split"] == {
        "group": "Flat",
        "paid_by": "Sam",
        "total": "30.00",
        "owes": {"me": "30.00"},
    }
    # The agent must know that these words are not from its own person.
    assert entry["written_by"] == "Sam"
    assert "already_there" in agent("log_transactions", account="Chequing", rows=rows)
    all_even()
    agent("undo", undo_id=logged["undo_id"])
    assert len(flat.robin.get("checks")["checks"]) == 1
    all_even()


def test_what_one_person_paid_never_clears_what_another_one_paid(flat, make_agent):
    def send(payer, **more):
        row = {"date": "2026-02-12", "description": "Hotel", "amount": "90"} | more
        agent("log_transactions", rows=[row | {"split": {"paid_by": payer}}])
        return len(flat.robin.get("checks")["checks"])

    agent = make_agent()
    assert send("Sam", status="pending") == 1
    assert send("Mia") == 1
    assert send("Sam", if_duplicate="keep") == 0


UNKNOWN = {"kind": "income", "from_account": None, "description": "E-TRANSFER 0055"}


@pytest.mark.parametrize("turned", [1, -1])
@pytest.mark.parametrize(
    ("other", "final", "left"),
    [
        ({"person": "Mia"}, {"person": "sam"}, ("Flat", "Mia")),
        ({"person": "Mia"}, {"person": "Mia"}, ("Flat", "Sam")),
        ({"person": "Sam", "from_account": "Trip"}, {"person": "Sam"}, ("Trip", "Sam")),
        # Not known yet who sent it. The final row says it, so it is the other one.
        (UNKNOWN, {"person": "Sam"}, (None, None)),
        (UNKNOWN, {"person": "Sam", "description": "E-TRANSFER 0055"}, (None, None)),
    ],
)
def test_a_repayment_clears_only_the_one_of_that_person_in_that_group(
    flat, make_agent, other, final, left, turned
):
    def send(*rows):
        given = {"description": "E-TRANSFER", "amount": "90", "kind": "transfer"}
        given |= {"from_account": "Flat", "date": "2026-02-10"}
        agent("log_transactions", account="Chequing", rows=[given | row for row in rows])

    flat.robin.post("groups", {"name": "Trip", "people": ["Sam"]})
    agent = make_agent()
    pending = [{"person": "Sam", "date": "2026-02-09"}, other]
    send(*[row | {"status": "pending"} for row in pending][::turned])
    send(final)
    (check,) = flat.robin.get("checks")["checks"]
    assert (check["row"].get("from_account"), check["row"].get("person")) == left


@pytest.mark.parametrize("turned", [1, -1])
def test_what_is_split_with_one_group_never_clears_what_is_split_with_another(
    flat, make_agent, turned
):
    def send(*rows):
        hotel = {"date": "2026-02-10", "description": "Hotel", "amount": "90"}
        agent("log_transactions", account="Chequing", rows=[hotel | row for row in rows])

    flat.robin.post("groups", {"name": "Trip", "people": ["Alex"]})
    agent = make_agent()
    pending = [{"split": {"group": "Flat"}, "date": "2026-02-09"}, {"split": {"group": "Trip"}}]
    send(*[row | {"status": "pending"} for row in pending][::turned])
    send({"split": {"group": "Flat"}})
    (check,) = flat.robin.get("checks")["checks"]
    assert check["row"]["split"]["parts"].keys() == {"me", "Alex"}


@pytest.mark.parametrize("turned", [1, -1])
@pytest.mark.parametrize("pending", [{}, {"person": "Sam"}])
@pytest.mark.parametrize("final", [{}, {"person": "Sam"}])
def test_the_only_other_person_of_a_group_need_not_be_named(
    flat, make_agent, pending, final, turned
):
    def send(*rows):
        agent("log_transactions", account="Chequing", rows=[{"amount": "10"} | row for row in rows])

    flat.robin.post("groups", {"name": "Trip", "people": ["Sam"]})
    agent = make_agent()
    sent = {"kind": "transfer", "from_account": "Trip"}
    repaid = {"date": "2026-12-09", "description": "E-TRANSFER"} | sent | pending
    income = {"date": "2026-12-10", "description": "E-TRANSFER 0055", "kind": "income"}
    send(*[row | {"status": "pending"} for row in (repaid, income)][::turned])
    send({"date": "2026-12-10", "description": "E-TRANSFER 0055"} | sent | final)
    (check,) = flat.robin.get("checks")["checks"]
    assert (check["row"]["kind"], check["row"]["date"]) == ("income", "2026-12-10")


@pytest.mark.parametrize("split", [None, {"group": "Flat"}])
def test_a_final_row_that_names_no_group_says_nothing_about_it(flat, make_agent, split):
    def send(*rows):
        given = {"date": "2026-02-10", "amount": "90"}
        agent("log_transactions", account="Chequing", rows=[given | row for row in rows])
        return {item["row"]["description"] for item in flat.robin.get("checks")["checks"]}

    agent = make_agent()
    shared = {"description": "Bakery", "split": {"group": "Flat"}, "status": "pending"}
    assert len(send({"description": "Cinema", "status": "pending"}, shared)) == 2
    left = send({"description": "POS 7"} | ({"split": split} if split else {}))
    assert left == ({"Cinema"} if split else {"Cinema", "Bakery"})


def test_an_agent_splits_a_statement_in_one_call(flat, make_agent):
    agent = make_agent()
    group = agent("get_overview")["groups"][0]
    assert (group["name"], group["people"], group["to_settle"]) == ("Flat", ["Sam", "Mia"], [])
    rows = [
        {"date": "2026-02-01", "description": "CITYVIEW RENT 4417", "amount": "1800", "split": {}},
        {"date": "2026-02-02", "description": "NIGHT BUS", "amount": "4.50"},
        {
            "date": "2026-02-03",
            "description": "E-TRANSFER MIA",
            "amount": "600.00",
            "kind": "transfer",
            "from_account": "Flat",
            "person": "Mia",
        },
    ]
    answer = agent("log_transactions", account="Chequing", rows=rows)
    assert (answer["recorded"], answer["balance"]["balance"]) == (3, "3795.50")
    assert owed(flat.robin) == {"Robin": "600.00", "Sam": "-600.00", "Mia": "0.00"}
    # Sam sees the words of the bank's text, never its numbers.
    assert flat.sam.get("entries")["entries"][0]["merchant"] == "Cityview Rent"
    settled = agent("settle_up", person="Sam", account="Chequing")
    assert settled["groups"][0]["to_settle"] == []
    assert agent("get_summary", period="2026-02")["spent"] == "604.50"
    all_even()


def test_a_question_cannot_be_skipped(flat):
    """Or the two books would differ for good."""
    add(flat.robin, "60.00", split={"paid_by": "Sam"})
    skip = {"ids": [ask(flat.sam)["id"]], "answer": "skip"}
    assert "ask Robin" in flat.sam.post("checks/answer", skip, status=409)["message"]
    assert ask(flat.sam)


def test_a_new_split_leaves_the_account_of_the_payer_alone(flat):
    split = {"paid_by": "Sam", "amounts": {"me": "30", "Sam": "30", "Mia": "30"}}
    entry = add(flat.robin, "90.00", split=split)
    answer(flat.sam, ask(flat.sam), account="Chequing")
    split = {"paid_by": "Sam", "amounts": {"me": "20", "Sam": "60", "Mia": "10"}}
    flat.robin.patch(f"entries/{entry['id']}", {"split": split})
    assert (chequing(flat.sam), spent(flat.sam)) == ("4910.00", "60.00")
    all_even()
    # The same is lent, but more was paid: that is Sam's account, so Sam has to agree.
    split = {"paid_by": "Sam", "amounts": {"me": "20", "Sam": "90", "Mia": "10"}}
    more = {"amount": "120", "split": split}
    flat.robin.patch(f"entries/{entry['id']}", more, status=409)
    all_even()


def test_undo_cannot_bring_back_what_is_no_longer_true(flat):
    entry = add(flat.robin, "90.00", split={"parts": {"me": "2", "Sam": "1"}})
    copy = flat.sam.get("entries")["entries"][0]["id"]
    after = flat.robin.patch(f"entries/{entry['id']}", {"split": {"paid_by": "Sam"}})
    assert [share["weight"] for share in after["split"]["shares"]] == [2, 1]
    steps = flat.sam.get(f"entries/{copy}/history")["history"]
    flat.sam.post(f"actions/{steps[-1]['action']}/undo", status=409)
    all_even()
    done = answer(flat.sam, ask(flat.sam), account="Chequing")
    first = flat.sam.post(f"actions/{done['action']}/undo")
    answer(flat.sam, ask(flat.sam), account="Chequing")
    assert "twice" in flat.sam.post(f"actions/{first['action']}/undo", status=409)["message"]
    all_even()


def test_another_own_account_or_another_group(flat):
    flat.robin.post("accounts", {"name": "Savings", "balance": "100"})
    add(flat.robin, "90.00")
    pay = {"account": "Chequing", "person": "Sam", "amount": "30", "direction": "they_paid"}
    paid = flat.robin.post("groups/settle", pay)
    moved = flat.robin.patch(f"entries/{paid['id']}", {"to_account": "Savings"})
    assert (moved["account"], moved["to_account"]) == ("Flat", "Savings")
    all_even()
    trip = flat.robin.post("groups", {"name": "Trip", "people": ["Sam"]})
    join(flat.robin, flat.sam, trip["id"], trip["people"][1]["id"])
    entry = add(flat.robin, "10.00", split={"group": "Flat"})
    other = {"split": {"group": "Trip"}}
    message = flat.robin.patch(f"entries/{entry['id']}", other, status=400)["message"]
    assert message == "Delete this and add it to the other group."
    all_even()


def test_what_sam_paid_waits_for_sam(flat):
    entry = add(flat.robin, "60.00", merchant="Dinner", split={"paid_by": "Sam"})
    assert (entry["account"], entry["amount"], entry["split"]["total"]) == (
        "Flat",
        "20.00",
        "60.00",
    )
    assert owed(flat.sam) == {"Robin": "-20.00", "Sam": "40.00", "Mia": "-20.00"}
    (question,) = flat.sam.get("checks")["checks"]
    assert question["ask"] == "You paid 60.00 for Dinner, in Flat. From which account?"
    changes = {"account": "Chequing", "category": "Eating out"}
    flat.sam.post(
        "checks/answer", {"ids": [question["id"]], "answer": "record", "changes": changes}
    )
    assert (chequing(flat.sam), spent(flat.sam, by="category")) == ("4940.00", "20.00")
    mine = flat.sam.get("entries")["entries"][0]
    assert (mine["amount"], mine["category"], mine["account"]) == (
        "60.00",
        "Eating out",
        "Chequing",
    )
    all_even()
    # Sam may still correct the category or the account, but not the amount.
    flat.sam.patch(f"entries/{mine['id']}", {"category": "Fun"})
    flat.sam.patch(f"entries/{mine['id']}", {"amount": "50"}, status=409)
    # Robin paid after all: Sam has it on an account, so Sam has to agree first.
    mend = {"split": {"paid_by": "me"}, "account": "Chequing"}
    flat.robin.patch(f"entries/{entry['id']}", mend, status=409)
    flat.sam.delete(f"entries/{mine['id']}")
    flat.robin.patch(f"entries/{entry['id']}", mend)
    assert flat.sam.get("checks")["checks"] == []
    assert owed(flat.sam) == {"Robin": "40.00", "Sam": "-20.00", "Mia": "-20.00"}
    all_even()


def test_card_numbers_stay_with_the_one_who_paid(flat, make_agent):
    row = {"date": "2026-02-01", "amount": "9", "split": {}, "description": "4500-1234 5678 9012"}
    make_agent()("log_transactions", account="Chequing", rows=[row])
    copy = flat.sam.get("entries")["entries"][0]
    assert (copy["merchant"], copy["bank_text"]) == ("", "")


def test_a_refund_goes_back_to_everyone(flat):
    add(flat.robin, "90.00")
    add(flat.robin, "30.00", kind="refund")
    assert owed(flat.robin) == {"Robin": "40.00", "Sam": "-20.00", "Mia": "-20.00"}
    assert spent(flat.robin) == spent(flat.sam) == "20.00"
    all_even()


def test_only_shared_things_are_seen(flat, make_agent):
    secret = {"note": "secret note", "event": "Secret trip", "category": "Secret habit"}
    flat.robin.post("events", {"name": "Secret trip"})
    flat.robin.post("categories", {"name": "Secret habit", "group": "Life"})
    flat.robin.post("accounts", {"name": "Secret stash", "balance": "777.00"})
    add(flat.robin, "90.00", merchant="Dinner", account="Secret stash", **secret)
    add(flat.robin, "12.34", merchant="Secret shop", split=None)
    add(flat.robin, "10.00", merchant="", split={"paid_by": "Sam"}, note="secret note")
    assert len(flat.sam.get("checks")["checks"]) == 1
    seen = [
        flat.sam.get(path)
        for path in ("me", "accounts", "entries", "checks", "events", "categories", "groups")
    ]
    group = flat.sam.get("groups")["groups"][0]["id"]
    seen.append(flat.sam.get(f"groups/{group}"))
    entry = flat.sam.get("entries")["entries"][0]["id"]
    seen += [flat.sam.get(f"entries/{entry}"), flat.sam.get(f"entries/{entry}/history")]
    text = str(seen).lower()
    assert "dinner" in text
    leaks = [word for word in ("secret", "stash", "777.00", "12.34") if word in text]
    assert leaks == [], text


def test_a_group_is_only_there_for_its_people(flat, make_book, make_api):
    stranger = make_api(make_book("Zoe").user)
    add(flat.robin, "90.00")
    assert stranger.get("groups")["groups"] == []
    sams = flat.sam.get("groups")["groups"][0]["id"]
    for group in (flat.id, sams):
        stranger.get(f"groups/{group}", status=404)
        stranger.patch(f"groups/{group}", {"name": "Mine"}, status=404)
        stranger.post(f"groups/{group}/people", {"name": "Zoe"}, status=404)
        stranger.post(f"groups/{group}/people/{flat.people['Mia']}/invite", status=404)
        stranger.delete(f"groups/{group}/people/{flat.people['Mia']}", status=404)
    stranger.post("groups/join", {}, status=404)
    # Not even Sam reaches it through the account of Robin.
    flat.sam.get(f"groups/{flat.id}", status=404)
    # Nor a person of another group through one's own group.
    own = stranger.post("groups", {"name": "Trip", "people": ["Alex"]})
    stranger.delete(f"groups/{own['id']}/people/{flat.people['Mia']}", status=404)
    accounts = [flat.id, sams]
    for account in accounts:
        stranger.post("entries", {"amount": "5", "split": {"group": account}}, status=400)


def test_joining_later_starts_with_what_is_open(flat, make_book, make_api):
    entry = add(flat.robin, "90.00")
    mia = make_api(make_book("Maria").user)
    group = join(flat.robin, mia, flat.id, flat.people["Mia"])
    page = mia.get(f"groups/{group}")
    assert (page["balance"], page["count"], page["entries"][0]["entry"]) == ("-30.00", 1, None)
    assert mia.get("summary", period="2026-02")["spent"] == "0.00"
    all_even()
    flat.robin.patch(f"entries/{entry['id']}", {"amount": "60.00"})
    assert owed(mia)["Mia"] == "-20.00"
    all_even()
    add(flat.robin, "30.00")
    assert mia.get("summary", period="2026-02")["spent"] == "10.00"
    all_even()
    flat.robin.delete(f"entries/{entry['id']}")
    all_even()
    # What was open on that day is not Mia's to delete or to undo.
    start = mia.get("entries", kind="opening")["entries"][0]["id"]
    mia.delete(f"entries/{start}", status=409)
    for step in mia.get(f"entries/{start}/history")["history"]:
        mia.post(f"actions/{step['action']}/undo", status=409)
    all_even()


def test_leaving_needs_even_accounts(flat):
    entry = add(flat.robin, "90.00", split={"parts": {"me": "1", "Sam": "1"}})
    group = flat.sam.get("groups")["groups"][0]
    place = f"groups/{group['id']}/people/{flat.people['Sam']}"
    assert "Sam owes 45.00" in flat.sam.delete(place, status=400)["message"]
    paid = flat.sam.post("groups/settle", {"account": "Chequing", "person": "Robin"})
    flat.sam.delete(place)
    assert flat.sam.get("groups")["groups"] == []
    flat.sam.get(f"groups/{group['id']}", status=404)
    assert spent(flat.sam) == "45.00"
    assert flat.sam.get(f"entries/{paid['id']}")["split"]["total"] == "45.00"
    # What Sam agreed to stays. The rest of the entry is still Robin's.
    flat.robin.patch(f"entries/{entry['id']}", {"category": "Fun", "note": "x"})
    problem = flat.robin.patch(f"entries/{entry['id']}", {"amount": "10"}, status=409)
    assert problem["code"] == "left_group"
    assert list(owed(flat.robin)) == ["Robin", "Mia"]
    assert add(flat.robin, "10.00")["split"]["shares"][1]["name"] == "Mia"
    # Coming back means a new group, so the old books stay as they were agreed.
    message = flat.robin.post(f"groups/{flat.id}/people", {"name": "Sam"}, status=400)["message"]
    assert "left this group" in message
    again = flat.robin.post(f"groups/{flat.id}/people", {"name": "Sammy"})["id"]
    link = flat.robin.post(f"groups/{flat.id}/people/{again}/invite")["link"]
    flat.sam.post("invites/accept", {"token": link.split("=")[1]})
    assert "left this group" in flat.sam.post("groups/join", {}, status=409)["message"]
    flat.robin.delete(f"groups/{flat.id}/people/{again}")
    # A name can be taken out and come back.
    flat.robin.post(f"groups/{flat.id}/people", {"name": "Alex"})
    alex = flat.robin.get(f"groups/{flat.id}")["people"][-1]["id"]
    flat.robin.delete(f"groups/{flat.id}/people/{alex}")
    assert flat.robin.post(f"groups/{flat.id}/people", {"name": "alex"})["id"] == alex


def test_a_new_name_reaches_every_book(flat):
    flat.sam.post("accounts", {"name": "Home"})
    flat.robin.patch(f"groups/{flat.id}", {"name": "Home"})
    assert flat.robin.get("groups")["groups"][0]["name"] == "Home"
    assert flat.sam.get("groups")["groups"][0]["name"] == "Home 2"
    group = flat.sam.get("groups")["groups"][0]["id"]
    for path, body in ((f"accounts/{group}/balance", {"balance": "5"}),):
        assert "group" in flat.sam.post(path, body, status=400)["message"]
    assert "group" in flat.sam.patch(f"accounts/{group}", {"closed": True}, status=400)["message"]


def test_an_invite_is_for_one_place(flat, make_api, make_book):
    path = f"groups/{flat.id}/people/{flat.people['Mia']}/invite"
    old = flat.robin.post(path)["link"].split("=")[1]
    new = flat.robin.post(path)["link"].split("=")[1]
    guest = make_api(make_book("Zoe").user)
    guest.post("invites/accept", {"token": old}, status=400)
    # The one who made the link cannot use it up.
    flat.robin.post("invites/accept", {"token": new})
    assert flat.robin.get("me")["invitation"] is None
    guest.post("invites/accept", {"token": new})
    assert guest.get("me")["invitation"] == {"group": "Flat", "currency": "CAD", "from": "Robin"}
    guest.post("groups/decline")
    assert guest.get("me")["invitation"] is None
    guest.post("groups/join", {}, status=404)
    flat.robin.post(f"groups/{flat.id}/people/{flat.people['Sam']}/invite", status=400)


def test_other_currencies(flat, make_book, make_api):
    pierre = make_api(make_book("Pierre", currency="EUR", time_zone="Europe/Paris").user)
    flat.robin.post(f"groups/{flat.id}/people", {"name": "Pierre"})
    place = flat.robin.get(f"groups/{flat.id}")["people"][-1]["id"]
    link = flat.robin.post(f"groups/{flat.id}/people/{place}/invite")["link"]
    pierre.post("invites/accept", {"token": link.split("=")[1]})
    assert pierre.post("groups/join", {}, status=400)["field"] == "rate"
    pierre.post("groups/join", {"rate": "0.65"})
    add(flat.robin, "100.00", split={"parts": {"me": "1", "Pierre": "1"}})
    entry = pierre.get("entries")["entries"][0]
    assert (entry["amount"], entry["currency"], entry["home_amount"]) == ("50.00", "CAD", "32.50")
    # Paid in US dollars, split in the currency of the group.
    flat.robin.post("accounts", {"name": "US card", "kind": "card", "currency": "USD"})
    paid = {"account": "US card", "home_amount": "140.00"}
    entry = add(flat.robin, "100.00", **paid, split={"parts": {"me": "1", "Pierre": "1"}})
    assert (entry["amount"], entry["split"]["total"]) == ("100.00", "140.00")
    assert entry["lines"][0] == {"category": None, "amount": "50.00", "home_amount": "70.00"}
    assert owed(flat.robin)["Pierre"] == "-120.00"
    pierre.post("accounts", {"name": "Compte", "balance": "100"})
    message = add(
        pierre, "10", account="Compte", split={"parts": {"me": "1", "Sam": "1"}}, status=400
    )
    assert "in CAD" in message["message"]
    all_even()


@pytest.mark.parametrize("seed", range(4))
def test_any_order_of_steps_keeps_every_book_right(flat, seed):
    """Random splits, changes, deletions, payments, answers and undos by both people."""
    dice = random.Random(seed)
    names = ["Robin", "Sam", "Mia"]
    for _ in range(35):
        api, me = dice.choice([(flat.robin, "Robin"), (flat.sam, "Sam")])
        others = [name for name in names if name != me]
        step = dice.randrange(6)
        path, body, send = "entries", None, "post"
        recorded = [e for e in api.get("entries")["entries"] if e["kind"] != "opening"]
        checks = api.get("checks")["checks"]
        if step <= 1 or not recorded:
            who = dice.sample(names, dice.randint(2, 3))
            split = {"parts": {name: str(dice.randint(1, 4)) for name in {me, *who}}}
            body = {
                "amount": show(dice.randint(3, 99_999), "CAD"),
                "kind": dice.choice(["expense", "expense", "refund"]),
                "merchant": dice.choice(["Dinner", "Rent", "Taxi"]),
                "split": split,
            }
            if dice.random() < 0.3:
                split["paid_by"] = dice.choice(others)
            else:
                body["account"] = "Chequing"
        elif step == 2:
            body = {"person": dice.choice(others), "amount": show(dice.randint(1, 9_999), "CAD")}
            body |= {"account": "Chequing", "direction": dice.choice(["i_paid", "they_paid"])}
            path = "groups/settle"
        elif step == 3 and checks:
            question = dice.choice(checks)
            body = {"ids": [question["id"]], "answer": "record"}
            path = "checks/answer"
            if question["match"] and dice.random() < 0.5:
                body["same"] = question["match"]["id"]
            else:
                body["changes"] = {"account": "Chequing"}
        elif step == 4:
            path, send = f"entries/{dice.choice(recorded)['id']}", dice.choice(["patch", "delete"])
            body = {"amount": show(dice.randint(3, 99_999), "CAD")} if send == "patch" else None
        else:
            entry = dice.choice(recorded)["id"]
            steps = api.get(f"entries/{entry}/history")["history"]
            path = f"actions/{dice.choice(steps)['action']}/undo"
        response = api.client.generic(
            send.upper(),
            f"/api/{path}",
            json.dumps(body) if body else "",
            content_type="application/json",
        )
        assert response.status_code in {200, 400, 409}, response.content
        all_even()
    assert Account.objects.filter(kind="group").count() == 2
    assert Entry.objects.filter(copy_of__isnull=False).count() > 2


def test_names_and_groups_explain_what_is_wrong(flat):
    path = f"groups/{flat.id}/people"
    for name, words in (
        ("sam", "already"),
        ("me", "already"),
        ("", "a name"),
        ("x" * 61, "a name"),
    ):
        assert words in flat.robin.post(path, {"name": name}, status=400)["message"]
    assert "a name" in flat.robin.post("groups", {"name": " "}, status=400)["message"]
    flat.robin.post("groups", {"name": "Trip", "people": ["Alex"]})
    assert "Flat, Trip" in add(flat.robin, "9", status=400)["message"]
    assert (
        "Flat, Trip"
        in flat.robin.post("groups/settle", {"account": "Chequing"}, status=400)["message"]
    )
    pay = {"account": "Chequing", "group": "Flat"}
    assert "With whom" in flat.robin.post("groups/settle", pay, status=400)["message"]
    add(flat.robin, "9", split={"group": "Flat"})
    wrong = pay | {"person": "Sam", "direction": "i_paid"}
    assert "other way round" in flat.robin.post("groups/settle", wrong, status=400)["message"]
    both = {"kind": "transfer", "account": "Flat", "to_account": "Trip", "split": None}
    assert "own accounts" in add(flat.robin, "9", status=400, **both)["message"]
    own = flat.robin.post("groups/settle", pay | {"group": "Chequing"}, status=400)
    assert "not a group" in own["message"]


def test_a_waiting_row_says_that_it_is_shared(flat, book):
    """Ask me first: the person sees who owes a part, and can take it back."""

    def waits(split, shop="OAK ST"):
        rows = [{"date": "2026-02-01", "amount": "90", "description": shop, "split": split}]
        log(book, BatchInput(account="Chequing", rows=rows), by="Claude", ask_first=True)
        return flat.robin.get("checks")["checks"][0]

    equal = waits({})
    assert equal["row"]["split"] == {
        "group": flat.id,
        "paid_by": "me",
        "parts": {"me": "1", "Sam": "1", "Mia": "1"},
    }
    answer(flat.robin, equal, split=None)
    assert owed(flat.robin) == {"Robin": "0.00", "Sam": "0.00", "Mia": "0.00"}
    uneven = waits({"parts": {"me": "1", "Sam": "2"}}, "ELM ST")
    assert uneven["row"]["split"]["amounts"] == {"me": "30.00", "Sam": "60.00"}
    answer(flat.robin, uneven, split=uneven["row"]["split"], note="ok")
    assert owed(flat.robin) == {"Robin": "60.00", "Sam": "-60.00", "Mia": "0.00"}


@pytest.mark.parametrize("account", [{}, {"account": "Chequing"}])
def test_an_agent_records_what_someone_else_paid(flat, make_agent, account):
    """No money moved on an account of the person, so the agent need not name one."""
    row = {"date": "2026-02-03", "amount": "120", "description": "Groceries"}
    row["split"] = {"paid_by": "Sam"}
    logged = make_agent()("log_transactions", rows=[row], **account)
    assert logged["recorded"] == 1
    assert chequing(flat.robin) == "5000.00"
    assert owed(flat.robin) == {"Robin": "-40.00", "Sam": "80.00", "Mia": "-40.00"}
    assert "already_there" in make_agent()("log_transactions", rows=[row])
    del row["split"]
    refused = make_agent()("log_transactions", error=True, rows=[row])
    assert refused["errors"][0]["fix"] == "From which account?"


def test_ask_me_first_shows_who_paid(flat, make_agent):
    row = {"date": "2026-02-03", "amount": "120", "description": "Groceries"}
    row["split"] = {"paid_by": "Sam", "amounts": {"me": "20", "Sam": "100"}}
    make_agent("ask")("log_transactions", rows=[row])
    (check,) = flat.robin.get("checks")["checks"]
    assert check["row"]["split"]["paid_by"] == "Sam"
    answer(flat.robin, check, split=check["row"]["split"], note="milk")
    assert owed(flat.robin) == {"Robin": "-20.00", "Sam": "20.00", "Mia": "0.00"}
