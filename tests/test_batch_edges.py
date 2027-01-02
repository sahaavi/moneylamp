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


@pytest.mark.parametrize("names", [{}, {"to_account": "Dollars"}])
@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_other_amount_is_a_missing_one(money, send, names, blank):
    move = {"kind": "transfer", "from_account": "Chequing", "amount": "100", "other_amount": blank}
    answer = send("Dollars", move | names, {"description": "Snack"})
    assert [error["field"] for error in answer["errors"]] == ["other_amount"]
    assert answer["recorded"] == 0
    assert not Entry.objects.exclude(kind="opening").exists()


@pytest.mark.parametrize(
    ("account", "amount", "other_amount"), [("Chequing", "137", "100"), ("Dollars", "100", "137")]
)
def test_a_move_may_name_both_its_accounts(money, send, account, amount, other_amount):
    move = {"kind": "transfer", "from_account": "Chequing", "to_account": "Dollars"}
    answer = send(account, move | {"amount": amount, "other_amount": other_amount}, {})
    assert answer["recorded"] == 2
    (entry,) = money.get("entries", kind="transfer")["entries"]
    assert (entry["account"], entry["amount"]) == ("Chequing", "137.00")
    assert (entry["to_account"], entry["to_amount"]) == ("Dollars", "100.00")


@pytest.mark.parametrize(
    ("sender", "receiver", "fix"),
    [
        ("Visa", "Dollars", "not on Chequing. Send it in a call of its own"),
        ("Visa", "Visa", "not on Chequing. Send it in a call of its own"),
        ("Chequing", "Chequing", "two different accounts"),
    ],
)
def test_a_move_that_names_the_wrong_accounts_is_refused(money, send, sender, receiver, fix):
    move = {"kind": "transfer", "from_account": sender, "to_account": receiver}
    answer = send("Chequing", move)
    assert answer["recorded"] == 0
    assert fix in answer["errors"][0]["fix"]


def test_a_waiting_move_keeps_only_the_other_account(money, send):
    """The page shows the account of the row itself, so it would be there twice."""
    send("Visa", PAID_IN | {"to_account": "visa", "status": "pending"})
    row = checks(money)[0]["row"]
    assert (row["from_account"], "to_account" in row) == ("Chequing", False)
    assert send("Visa", PAID_IN)["recorded"] == 1
    assert checks(money) == []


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


@pytest.mark.parametrize("turned", [1, -1])
@pytest.mark.parametrize(
    ("first", "second", "final", "left"),
    [
        # The name of the shop says more than a text that many shops share.
        ("CARD 10 Lemon", "PAYPAL*1 09", "PAYPAL*3 11 Lemon", ["PAYPAL*1"]),
        ("PAYPAL*1 10 Lemon", "PAYPAL*2 10 Plum", "PAYPAL*3 11", ["PAYPAL*1", "PAYPAL*2"]),
        ("PAYPAL*1 09 Lemon", "PAYPAL*2 10 Plum", "PAYPAL*2 11", ["PAYPAL*1"]),
        ("PAYPAL*1 09 Lemon", "PAYPAL*2 10 Lemon", "PAYPAL*3 11", ["PAYPAL*2"]),
        ("PAYPAL*1 09", "PAYPAL*2 10 Lemon", "PAYPAL*3 11", ["PAYPAL*1", "PAYPAL*2"]),
        # The very same text says more than a text that is only alike.
        ("PAYPAL*1 09", "PAYPAL*2 10 Lemon", "PAYPAL*2 11", ["PAYPAL*1"]),
        # Two different names are two shops, also with the same text.
        ("PAYPAL*1 09 Lemon", "POS*7 10", "PAYPAL*1 11 Plum", ["PAYPAL*1", "POS*7"]),
        ("PAYPAL*1 09 Lemon", "PAYPAL*2 10", "PAYPAL*1 11 Plum", ["PAYPAL*1", "PAYPAL*2"]),
    ],
)
def test_a_text_that_many_shops_share_is_not_a_shop(
    money, send, first, second, final, left, turned
):
    def read(text):
        description, day, *name = text.split()
        named = {"merchant": name[0]} if name else {}
        return {"description": description, "date": f"2026-12-{day}"} | named

    send("Visa", *[read(text) | {"status": "pending"} for text in (first, second)][::turned])
    send("Visa", read(final))
    assert sorted(item["row"]["description"] for item in checks(money)) == left


@pytest.mark.parametrize("turned", [1, -1])
@pytest.mark.parametrize("names", [("Cafe 21", "Cafe 99"), ("A1 Pizza", "B2 Pizza")])
@pytest.mark.parametrize(
    ("final", "left"),
    [
        (lambda name: {"description": "POS C", "merchant": name}, 1),
        (lambda name: {"description": name.upper()}, 1),
        (lambda name: {"description": "CARD PURCHASE"}, 2),
    ],
)
def test_a_number_in_the_name_of_a_shop_belongs_to_the_name(
    money, send, names, final, left, turned
):
    pending = [
        {"description": "POS A", "merchant": names[0]},
        {"description": "POS B", "merchant": names[1], "date": "2026-12-09"},
    ]
    send("Visa", *[row | {"status": "pending"} for row in pending][::turned])
    assert send("Visa", final(names[0]) | {"date": "2026-12-11"})["recorded"] == 1
    assert sorted(item["row"]["merchant"] for item in checks(money)) == sorted(names[-left:])


@pytest.mark.parametrize("turned", [1, -1])
@pytest.mark.parametrize(
    ("first", "second", "final", "left"),
    [
        # Capital letters say nothing. Letters next to a digit do.
        ("PAYPAL *LEMON123", "PAYPAL *PLUM456", "paypal *lemon123", ["PAYPAL *PLUM456"]),
        ("PAYPAL *LEMON123", "PAYPAL *PLUM456", "PAYPAL *LEMON123", ["PAYPAL *PLUM456"]),
        ("PAYPAL *LEMON123", "PAYPAL *PLUM456", "PAYPAL *PEAR789", None),
        ("PAYPAL *LEMON123", "CINEMA", "PAYPAL *PLUM456", None),
        ("A1 PIZZA", "CINEMA", "B2 PIZZA", None),
        # The bank adds the number of the store to the name.
        ("POS A = A1 Pizza", "POS B = Pizza", "A1 PIZZA 0031", ["POS B"]),
        ("POS A = Pizza", "POS B = A1 Pizza", "PIZZA 0031", ["POS B"]),
        ("POS A = Cafe 21", "POS B = Cafe", "CAFE 21 0031", ["POS B"]),
        ("POS A = Cafe 21", "POS B = Cafe 99", "CAFE 21 0031", ["POS B"]),
        ("CAFE 21", "CAFE 99", "CAFE 21 0031", ["CAFE 99"]),
        ("POS A = Cafe 99", "CINEMA", "CAFE 21 0031", None),
        ("GREENLEAF MARKET 118", "CINEMA", "Greenleaf Market 204", ["CINEMA"]),
        # The name says the first one, the text says the second one.
        ("CAFE 21 4001", "CARD PURCHASE", "CARD PURCHASE = Cafe 21", None),
        ("CAFE 21 4001", "CINEMA", "CARD PURCHASE = Cafe 21", ["CINEMA"]),
        # A text that is only the name is as good as the name.
        ("CAFE", "CAFE 21", "CARD PURCHASE = Cafe", ["CAFE 21"]),
        ("CAFE 21", "CAFE", "CARD PURCHASE = Cafe 21", ["CAFE"]),
        # Only a number is different, and the final row has neither. It can be two shops.
        ("PAYPAL *1", "PAYPAL *2", "PAYPAL *3", None),
        ("CAFE 4001", "CAFE 21", "CARD PURCHASE", None),
        ("PAYPAL *1", "PAYPAL *2", "PAYPAL *1", ["PAYPAL *2"]),
        # One text with a number less is not more alike.
        ("PAYPAL *1 = Lemon", "PAYPAL = Plum", "PAYPAL *3", None),
    ],
)
def test_a_text_is_compared_with_all_its_letters_and_numbers(
    money, send, first, second, final, left, turned
):
    def read(text, day):
        description, _, name = text.partition(" = ")
        named = {"merchant": name} if name else {}
        return {"description": description, "date": f"2026-12-{day}"} | named

    pending = [read(first, "10"), read(second, "09")]
    send("Visa", *[row | {"status": "pending"} for row in pending][::turned])
    assert send("Visa", read(final, "11"))["recorded"] == 1
    both = [row["description"] for row in pending]
    assert sorted(item["row"]["description"] for item in checks(money)) == sorted(left or both)


@pytest.mark.parametrize("turned", [(1, 1), (1, -1), (-1, 1), (-1, -1)])
def test_a_final_row_makes_room_when_only_that_gives_every_row_its_own(money, send, turned):
    """POS B is too late for the cinema. So POS A, of the same day as the bakery, was the cinema."""
    pending = [{"description": "Cinema", "date": "2026-12-05"}, {"description": "Bakery"}]
    send("Visa", *[row | {"status": "pending"} for row in pending][:: turned[0]])
    final = [{"description": "POS A"}, {"description": "POS B", "date": "2026-12-14"}]
    assert send("Visa", *final[:: turned[1]])["recorded"] == 2
    assert checks(money) == []


@pytest.mark.parametrize("turned", [1, -1])
def test_a_row_that_is_not_clear_by_its_text_does_not_go_by_its_amount(money, send, turned):
    """Two of the three of PayPal are final, and nothing says which two."""
    pending = [
        {"description": "PAYPAL *1", "date": "2026-12-20"},
        {"description": "PAYPAL *2", "date": "2026-12-12"},
        {"description": "PAYPAL *3", "date": "2026-12-11", "merchant": "Lemon"},
        {"description": "Cinema", "amount": "300"},
    ]
    send("Visa", *[row | {"status": "pending"} for row in pending][::turned])
    final = [{"description": "PAYPAL *8"}, {"description": "PAYPAL *9", "date": "2026-12-19"}]
    assert send("Visa", *final, {"description": "POS", "amount": "300"})["recorded"] == 3
    left = {item["row"]["description"]: item["row"].get("merchant") for item in checks(money)}
    assert left == {"PAYPAL *1": None, "PAYPAL *2": None, "PAYPAL *3": "Lemon"}


@pytest.mark.parametrize("turned", [1, -1])
def test_a_sure_row_goes_and_the_rows_behind_it_stay_when_they_are_not_clear(money, send, turned):
    """PAYPAL *1 is one of the two final rows. The other one can be *3 or Plum."""
    pending = [
        {"description": "PAYPAL *3"},
        {"description": "PAYPAL *1", "date": "2026-12-11"},
        {"description": "PAYPAL *2", "date": "2026-12-12", "merchant": "Plum"},
    ]
    send("Visa", *[row | {"status": "pending"} for row in pending][::turned])
    final = [{"description": "PAYPAL *1", "merchant": "Lemon"}, {"description": "PAYPAL *1"}]
    assert send("Visa", *[row | {"date": "2026-12-13"} for row in final])["recorded"] == 2
    left = {item["row"]["description"] for item in checks(money)}
    assert left == {"PAYPAL *2", "PAYPAL *3"}


@pytest.mark.parametrize("turned", [1, -1])
def test_a_shop_with_two_final_rows_leaves_the_other_shop_alone(money, send, turned):
    """The second final row is the card's own, so it says nothing about Lemon."""
    pending = [
        {"description": "CARD *1", "date": "2026-12-16", "merchant": "Plum"},
        {"description": "PAYPAL *2", "merchant": "Plum"},
        {"description": "PAYPAL *3", "date": "2026-12-13", "merchant": "Lemon"},
    ]
    send("Visa", *[row | {"status": "pending"} for row in pending][::turned])
    final = [pending[0], {"description": "CARD *4", "date": "2026-12-20"}]
    assert send("Visa", *final)["recorded"] == 2
    assert [item["row"]["merchant"] for item in checks(money)] == ["Lemon"]


def test_a_row_with_its_own_final_row_goes_whatever_is_unclear_about_the_others(money, send):
    shops = ("Bakery", "Cinema", "Kiosk")
    send("Visa", *[{"status": "pending", "description": shop} for shop in shops])
    assert send("Visa", *[{"description": "Bakery", "merchant": "Bakery"}] * 2)["recorded"] == 2
    assert {item["row"]["description"] for item in checks(money)} == {"Cinema", "Kiosk"}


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
