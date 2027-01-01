"""Ways a statement could lose or double a row. An independent review found each of these."""

import pytest

from moneylamp.book.batches import BatchInput, log
from moneylamp.book.models import Entry, HeldRow, Posting

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def december(freeze_day):
    freeze_day(2026, 12, 26)


@pytest.fixture
def money(book, api):
    api.post("accounts", {"name": "Chequing", "balance": "3000", "as_of": "2026-11-01"})
    visa = {"name": "Visa", "kind": "card", "balance": "240", "as_of": "2026-11-01"}
    api.post("accounts", visa)
    dollars = {"name": "Dollars", "currency": "USD", "rate": "1.4", "as_of": "2026-11-01"}
    api.post("accounts", dollars | {"balance": "500"})
    return api


@pytest.fixture
def send(book):
    def send(account, *rows, ask_first=False, **more):
        data = {"account": account, "rows": [row(**changes) for changes in rows]} | more
        return log(book, BatchInput.model_validate(data), by="Claude", ask_first=ask_first)

    return send


def row(**changes):
    return {"date": "2026-12-10", "description": "Shop", "amount": "10"} | changes


def moves():
    return list(Entry.objects.filter(kind="transfer", deleted=False).order_by("date"))


def checks(money):
    return money.get("checks")["checks"]


def test_a_move_between_currencies_needs_both_amounts(money, send):
    move = {"kind": "transfer", "from_account": "Chequing", "amount": "72"}
    assert send("Dollars", move)["errors"][0]["field"] == "other_amount"
    assert send("Dollars", move | {"other_amount": "100"})["recorded"] == 1
    sides = Posting.objects.filter(entry__kind="transfer").values_list("currency", "amount")
    assert set(sides) == {("CAD", -10000), ("USD", 7200)}
    away = {"kind": "transfer", "to_account": "Chequing", "amount": "50"}
    assert send("Dollars", away)["errors"][0]["field"] == "other_amount"


def test_a_skipped_pending_row_does_not_hide_the_final_one(money, send):
    send("Visa", {"status": "pending"})
    money.post("checks/answer", {"ids": [checks(money)[0]["id"]], "answer": "skip"})
    assert send("Visa", {})["recorded"] == 1


def test_a_final_row_replaces_the_pending_one(money, send):
    send("Visa", {"status": "pending"}, {"status": "pending", "amount": "300"})
    assert send("Visa", {"date": "2026-12-12"})["recorded"] == 1
    assert [item["row"]["amount"] for item in checks(money)] == ["300.00"]


IN, OUT = {"kind": "refund"}, {"kind": "expense"}
PAID_IN = {"kind": "transfer", "from_account": "Chequing"}
PAID_OUT = {"kind": "transfer", "to_account": "Chequing"}


@pytest.mark.parametrize(
    ("pending", "final", "left"),
    [(OUT, IN, 1), (IN, OUT, 1), (OUT, PAID_IN, 1), (PAID_IN, PAID_OUT, 1), (IN, PAID_IN, 0)],
)
def test_money_back_and_money_spent_never_clear_each_other(money, send, pending, final, left):
    send("Visa", {"status": "pending"} | pending)
    assert send("Visa", {"date": "2026-12-12"} | final)["recorded"] == 1
    assert len(checks(money)) == left


@pytest.mark.parametrize(
    ("final", "left"),
    [
        (["BAKERY 0031"], ["Cinema"]),
        (["Cinema", "BAKERY 0031"], []),
        (["Cinema", "PAYPAL *4471"], []),
        (["PAYPAL *4471"], ["Bakery", "Cinema"]),
        (["PAYPAL *4471", "PAYPAL *4472"], []),
    ],
)
def test_the_pending_row_of_the_same_shop_goes(money, send, final, left):
    send("Visa", *[{"status": "pending", "description": shop} for shop in ("Cinema", "Bakery")])
    send("Visa", *[{"description": text, "if_duplicate": "keep"} for text in final])
    assert sorted(item["row"]["description"] for item in checks(money)) == left


@pytest.mark.parametrize(
    ("pending", "final", "left"),
    [
        ({"description": "SQ *LMN 4471"}, {"description": "SQ *LMN 4471", "merchant": "Lemon"}, 1),
        ({"description": "POS 7", "merchant": "Lemon"}, {"description": "LEMON 0031"}, 1),
        # A name that says more than the text of the bank.
        (
            {"description": "PAYPAL *1", "merchant": "Lemon"},
            {"description": "PAYPAL *2", "merchant": "Plum"},
            2,
        ),
    ],
)
def test_a_shop_is_known_by_its_name_or_the_text_of_the_bank(money, send, pending, final, left):
    send("Visa", *[shop | {"status": "pending"} for shop in ({"description": "Cinema"}, pending)])
    send("Visa", final)
    assert [item["row"]["description"] for item in checks(money)][-1] == "Cinema"
    assert len(checks(money)) == left


@pytest.mark.parametrize(("first", "left"), [("10", "09"), ("11", "10")])
def test_each_final_row_takes_one_pending_row_of_its_shop(money, send, first, left):
    send("Visa", *[{"status": "pending", "date": f"2026-12-{day}"} for day in ("09", "10")])
    send("Visa", {"date": f"2026-12-{first}"})
    assert [item["row"]["date"] for item in checks(money)] == [f"2026-12-{left}"]
    send("Visa", {"date": "2026-12-12", "if_duplicate": "keep"})
    assert checks(money) == []


def test_the_same_text_goes_before_an_older_row_of_the_same_shop(money, send):
    older, newer = {"description": "PAYPAL *1"}, {"description": "PAYPAL *2", "date": "2026-12-11"}
    send("Visa", older | {"status": "pending"}, newer | {"status": "pending"})
    send("Visa", newer | {"date": "2026-12-12"})
    assert [item["row"]["description"] for item in checks(money)] == ["PAYPAL *1"]


@pytest.mark.parametrize("turned", [(1, 1), (1, -1), (-1, 1), (-1, -1)])
@pytest.mark.parametrize(
    ("pending", "left"),
    [
        ({"Cinema": "05", "Bakery": "12"}, 0),
        # The first fits only one of the two final rows, but then the others are not clear either.
        ({"Cinema": "03", "Bakery": "09", "Kiosk": "12"}, 3),
    ],
)
def test_the_order_of_the_rows_changes_nothing(money, send, pending, left, turned):
    waiting = [
        {"status": "pending", "description": shop, "date": f"2026-12-{day}"}
        for shop, day in pending.items()
    ]
    final = [{"description": f"PAYPAL *{day}", "date": f"2026-12-{day}"} for day in ("09", "14")]
    send("Visa", *waiting[:: turned[0]])
    assert send("Visa", *final[:: turned[1]])["recorded"] == 2
    assert len(checks(money)) == left


def test_an_old_statement_leaves_newer_pending_rows(money, send):
    send("Visa", {"status": "pending", "amount": "300", "date": "2026-12-24"})
    november = {"from": "2026-11-01", "to": "2026-11-30"}
    send("Visa", {"date": "2026-11-10"}, statement=november)
    assert len(checks(money)) == 1
    december = {"from": "2026-12-01", "to": "2026-12-31"}
    send("Visa", {"date": "2026-12-11"}, statement=december)
    assert checks(money) == []


def test_a_skip_ends_when_the_entry_it_repeats_is_deleted(money, send):
    typed = money.post("entries", {"amount": "10", "account": "Visa", "date": "2026-12-10"})
    send("Visa", {"if_duplicate": "skip"})
    assert len(send("Visa", {})["already_there"]) == 1
    money.delete(f"entries/{typed['id']}")
    assert send("Visa", {})["recorded"] == 1


def test_skip_if_duplicate_records_when_there_is_no_duplicate(send, money):
    assert send("Visa", {"if_duplicate": "skip"})["recorded"] == 1


def test_a_skip_in_the_app_can_be_taken_back(money, send):
    send("Visa", {"sure": False})
    held = checks(money)[0]["id"]
    money.post("checks/answer", {"ids": [held], "answer": "skip"})
    assert checks(money) == []
    money.post("checks/answer", {"ids": [held], "answer": "restore"})
    assert checks(money)[0]["id"] == held


@pytest.mark.parametrize("days", [("07", "01"), ("01", "07")])
def test_the_closest_move_is_the_same_move(money, send, days):
    move = {"kind": "transfer", "account": "Chequing", "to_account": "Visa", "amount": "100"}
    money.post("entries", move | {"date": "2026-12-01"})
    paid = {"kind": "transfer", "from_account": "Chequing", "amount": "100"}
    answer = send("Visa", *[paid | {"date": f"2026-12-{day}"} for day in days])
    assert (answer["recorded"], len(answer["already_there"])) == (1, 1)
    assert [str(entry.date) for entry in moves()] == ["2026-12-01", "2026-12-07"]


def test_the_closest_entry_is_the_possible_duplicate(money, send):
    money.post("entries", {"amount": "10", "account": "Visa", "date": "2026-12-12"})
    answer = send("Visa", {"ref": "far"}, {"ref": "same day", "date": "2026-12-12"})
    assert [item["ref"] for item in answer["to_check"]] == ["same day"]


@pytest.mark.parametrize("together", [True, False])
def test_both_sides_of_a_waiting_move_become_one_entry(money, send, together):
    out = {"kind": "transfer", "to_account": "Visa", "amount": "500", "description": "TO VISA"}
    paid = {"kind": "transfer", "from_account": "Chequing", "amount": "500", "date": "2026-12-12"}
    send("Chequing", out, ask_first=True)
    send("Visa", paid, ask_first=True)
    ids = [item["id"] for item in checks(money)]
    for group in [ids] if together else [[ids[0]], [ids[1]]]:
        money.post("checks/answer", {"ids": group, "answer": "record"})
    assert (len(moves()), checks(money)) == (1, [])
    assert len(send("Chequing", out)["already_there"]) == 1
    assert len(send("Visa", paid)["already_there"]) == 1


def test_a_move_can_really_happen_twice(money, send):
    move = {"kind": "transfer", "account": "Chequing", "to_account": "Visa", "amount": "100"}
    money.post("entries", move | {"date": "2026-12-08"})
    paid = {"kind": "transfer", "from_account": "Chequing", "amount": "100"}
    assert send("Visa", paid | {"if_duplicate": "keep"})["recorded"] == 1
    assert len(moves()) == 2


def test_two_cheques_of_the_same_amount_are_two_cheques(money, send):
    send("Chequing", {"description": "CHEQUE 101"})
    answer = send("Chequing", {"description": "CHEQUE 102"})
    assert (len(answer["already_there"]), answer["to_check"][0]["why"]) == (0, "duplicate")


def test_a_move_with_other_wording_is_asked_up_to_seven_days(money, send):
    out = {"kind": "transfer", "to_account": "Visa", "date": "2026-12-01"}
    paid = {"kind": "transfer", "from_account": "Chequing", "date": "2026-12-06"}
    send("Chequing", out)
    assert len(send("Visa", paid | {"description": "PAYMENT"})["already_there"]) == 1
    again = send("Visa", paid | {"description": "PAYMENT RECEIVED"})
    assert (again["recorded"], again["to_check"][0]["why"]) == (0, "duplicate")


def test_a_corrected_amount_forgets_the_old_home_amount(money, send):
    send("Dollars", {"amount": "100", "home_amount": "150", "sure": False})
    held = checks(money)[0]["id"]
    fix = {"ids": [held], "answer": "record", "changes": {"amount": "10"}}
    money.post("checks/answer", fix)
    entry = money.get("entries", account="Dollars")["entries"][0]
    assert (entry["amount"], entry["home_amount"]) == ("10.00", "14.00")


def test_a_waiting_row_can_become_another_kind(money, send):
    move = {"kind": "transfer", "from_account": "Chequing", "sure": False}
    send("Visa", move)
    changes = {"kind": "refund", "category": "Clothes"}
    held = checks(money)[0]["id"]
    money.post("checks/answer", {"ids": [held], "answer": "record", "changes": changes})
    assert money.get("entries", kind="refund")["entries"][0]["category"] == "Clothes"


def test_both_statement_rows_stay_known_when_a_move_becomes_an_expense(money, send):
    out = {"kind": "transfer", "to_account": "Visa"}
    paid = {"kind": "transfer", "from_account": "Chequing", "description": "PAYMENT"}
    send("Chequing", out)
    send("Visa", paid)
    money.patch(f"entries/{moves()[0].pk}", {"kind": "expense"})
    assert len(send("Chequing", out)["already_there"]) == 1
    assert len(send("Visa", paid)["already_there"]) == 1


def test_small_edges(money, send):
    salary = next(c for c in money.get("categories")["categories"] if c["name"] == "Salary")
    money.post("rules", {"when": "acme", "category": salary["id"]})
    dinar = {"name": "Dinars", "currency": "KWD", "rate": "900000"}
    money.post("accounts", dinar)
    huge = {"account": "Dinars", "amount": "999999999999"}
    assert money.post("entries", huge, status=400)["field"] == "amount"
    assert HeldRow.objects.count() == 0


def test_a_waiting_row_reads_like_the_app_and_keeps_both_amounts(money, send):
    """Agents copy amounts and names as they find them. The form needs them as the app has them."""
    paid = {"kind": "transfer", "from_account": "chequing", "other_amount": "1,370.00"}
    shop = {"amount": "1,000.5", "category": "groceries", "description": "OAK STREET"}
    send("Dollars", paid | {"amount": "1,000"}, shop, ask_first=True)
    rows = {check["row"].get("kind", "expense"): check for check in money.get("checks")["checks"]}
    move = rows["transfer"]
    seen = [move["row"][name] for name in ("amount", "other_amount", "from_account")]
    assert seen == ["1000.00", "1370.00", "Chequing"]
    row = rows["expense"]["row"]
    assert (row["amount"], row["category"]) == ("1000.50", "Groceries")
    # What the form sends back when only the note is new.
    changes = {"kind": "transfer", "from_account": "Chequing", "to_account": None, "note": "x"}
    changes |= {"amount": "1000.00", "other_amount": "1370.00", "date": move["row"]["date"]}
    answer = {"ids": [move["id"]], "answer": "record", "changes": changes}
    money.post("checks/answer", answer)
    (entry,) = money.get("entries", limit=1)["entries"]
    assert (entry["account"], entry["amount"]) == ("Chequing", "1370.00")
    assert (entry["to_account"], entry["to_amount"]) == ("Dollars", "1000.00")
