"""Undo also takes back what a step did to the rows under To check."""

import pytest

from moneylamp.book.models import Action, HeldRow

pytestmark = pytest.mark.django_db
UNSURE = {"sure": False, "question": "Which card?"}
MOVE = {"kind": "transfer", "amount": "500"}


@pytest.fixture
def money(api):
    start = {"as_of": "2026-12-01"}
    api.post("accounts", {"name": "Chequing", "balance": "3000"} | start)
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "240"} | start)
    return api


@pytest.fixture
def agent(money, make_agent):
    return make_agent()


def send(agent, *rows, account="Visa", **more):
    rows = [{"description": "Shop", "amount": "10", "date": "2026-12-10"} | row for row in rows]
    return agent("log_transactions", account=account, rows=rows, **more)


def checks(money):
    """Everything a person sees under To check, in its order."""
    return money.get("checks")["checks"]


def names(money):
    return sorted(check["row"]["description"] for check in checks(money))


def recorded(money):
    entries = money.get("entries")["entries"]
    return sorted(entry["bank_text"] for entry in entries if entry["kind"] != "opening")


def add(money, *rows, **more):
    ids = [check["id"] for check in rows]
    return money.post("checks/answer", {"ids": ids, "answer": "record"} | more)["action"]


def skip(money, *rows):
    money.post("checks/answer", {"ids": [check["id"] for check in rows], "answer": "skip"})


def undo(money, action):
    return money.post(f"actions/{action}/undo")["action"]


def check_undo_and_back(money, step, before):
    """Undo, the undo of the undo, and undo again: each time exactly what was there."""
    after = (checks(money), recorded(money))
    for _ in range(2):
        undone = undo(money, step)
        assert (checks(money), recorded(money)) == before
        undo(money, undone)
        assert (checks(money), recorded(money)) == after
    undo(money, step)
    assert (checks(money), recorded(money)) == before


@pytest.mark.parametrize("changes", [None, {"amount": "12", "merchant": "Lemon", "note": "x"}])
def test_an_added_row_waits_again_after_undo(money, agent, changes):
    send(agent, UNSURE | {"description": "SQ *LMN 4471"}, UNSURE | {"description": "Cinema"})
    before = (checks(money), recorded(money))
    step = add(money, before[0][1], changes=changes)
    assert (names(money), recorded(money)) == (["Cinema"], ["SQ *LMN 4471"])
    check_undo_and_back(money, step, before)


def test_all_added_rows_wait_again_after_undo(money, make_agent):
    agent = make_agent("ask")
    shops = [{"description": f"Shop {number}", "amount": f"{number}1"} for number in range(1, 4)]
    send(agent, *shops)
    # Two rows of one move become one entry.
    send(agent, MOVE | {"to_account": "Visa", "description": "TO VISA"}, account="Chequing")
    send(agent, MOVE | {"from_account": "Chequing", "description": "PAYMENT"})
    before = (checks(money), recorded(money))
    assert len(before[0]) == 5
    step = add(money, *before[0])
    assert (checks(money), len(recorded(money))) == ([], 4)
    check_undo_and_back(money, step, before)


@pytest.mark.parametrize(
    "statement", [{}, {"statement": {"from": "2026-12-01", "to": "2026-12-26"}}]
)
def test_a_pending_row_waits_again_when_its_final_row_is_undone(money, agent, statement):
    send(agent, {"description": "Parking lot", "status": "pending"}, UNSURE | {"amount": "11"})
    before = (checks(money), recorded(money))
    step = send(agent, {"description": "PARKING LOT 7", "date": "2026-12-12"}, **statement)
    assert (names(money), recorded(money)) == (["Shop"], ["PARKING LOT 7"])
    check_undo_and_back(money, step["undo_id"], before)


def test_undo_takes_away_what_the_same_call_asked(money, agent):
    card_b = UNSURE | {"description": "Wrong card B", "amount": "72.22"}
    done = send(agent, {"description": "Wrong card A", "amount": "71.11"}, card_b)
    after = (checks(money), recorded(money))
    assert (names(money), recorded(money)) == (["Wrong card B"], ["Wrong card A"])
    undone = agent("undo", undo_id=done["undo_id"])
    assert (checks(money), recorded(money)) == ([], [])
    agent("undo", undo_id=undone["undo_id"])
    assert (checks(money), recorded(money)) == after
    check_undo_and_back(money, done["undo_id"], ([], []))


def test_undo_leaves_what_the_person_answered_since(money, agent):
    rows = [UNSURE | {"description": shop, "amount": "20"} for shop in ("Add", "Skip", "Open")]
    done = send(agent, {}, *[row | {"amount": f"2{n}"} for n, row in enumerate(rows)])
    waiting = {check["row"]["description"]: check for check in checks(money)}
    add(money, waiting["Add"])
    skip(money, waiting["Skip"])
    undone = undo(money, done["undo_id"])
    assert (checks(money), recorded(money)) == ([], ["Add"])
    # The skipped row stays known.
    assert "already_there" in send(agent, rows[1] | {"amount": "21"})
    undo(money, undone)
    assert (names(money), recorded(money)) == (["Open"], ["Add", "Shop"])


def test_undo_leaves_a_question_that_another_call_asked_too(money, agent):
    wrong = send(agent, UNSURE | {"amount": "20"}, {"description": "Wrong"})
    send(agent, UNSURE | {"amount": "20"}, {"description": "Right", "amount": "30"})
    before = checks(money)
    undo(money, wrong["undo_id"])
    assert (checks(money), recorded(money)) == (before, ["Right"])


def test_undo_takes_a_question_away_that_a_repeated_call_asked_again(money, agent):
    rows = ({}, UNSURE | {"amount": "20"})
    done = send(agent, *rows)
    assert "undo_id" not in send(agent, *rows)
    check_undo_and_back(money, done["undo_id"], ([], []))


@pytest.mark.parametrize("both_first", [True, False])
def test_a_move_repeated_with_one_or_both_accounts_is_the_same_question(money, agent, both_first):
    one = MOVE | UNSURE | {"to_account": "Visa"}
    both = one | {"from_account": "Chequing"}
    first, second = (both, one) if both_first else (one, both)
    step = send(agent, {}, first, account="Chequing")["undo_id"]
    send(agent, {}, second, account="Chequing")
    undo(money, step)
    assert (checks(money), recorded(money)) == ([], [])


def test_a_repeated_call_knows_a_row_that_was_kept_with_an_empty_account(money, agent):
    """Rows from before this rule can hold null for an account that was not named."""
    move = MOVE | UNSURE | {"from_account": None, "to_account": "Visa"}
    rows = ({}, {"description": "Parking", "amount": "20", "status": "pending"}, move)
    step = send(agent, *rows, account="Chequing")["undo_id"]
    kept = HeldRow.objects.get(why="unsure")
    kept.row |= {"from_account": None}
    kept.save()
    send(agent, *rows, account="Chequing")
    assert names(money) == ["Parking", "Shop"]
    check_undo_and_back(money, step, ([], []))


def test_a_question_asked_while_a_step_was_undone_waits_again(money, agent):
    step = send(agent, {})["undo_id"]
    undone = undo(money, step)
    send(agent, UNSURE)
    before = checks(money)
    undo(money, undone)
    assert (checks(money), recorded(money)) == ([], ["Shop"])
    undo(money, step)
    assert (checks(money), recorded(money)) == (before, [])


def test_undo_leaves_a_question_of_another_call_that_recorded_nothing(money, agent):
    row = UNSURE | {"amount": "20"}
    done = send(agent, {}, row)
    send(agent, row, UNSURE | {"description": "Cinema", "amount": "30"})
    before = checks(money)
    undo(money, done["undo_id"])
    assert (checks(money), recorded(money)) == (before, [])


def test_a_row_that_an_agent_skipped_waits_again_after_undo(money, agent):
    money.post("entries", {"amount": "10", "account": "Visa", "date": "2026-12-10"})
    send(agent, {})
    before = (checks(money), recorded(money))
    assert before[0][0]["why"] == "duplicate"
    done = send(agent, {"if_duplicate": "skip"}, {"description": "Cinema", "amount": "30"})
    assert checks(money) == []
    check_undo_and_back(money, done["undo_id"], before)


def test_a_row_that_was_recorded_again_does_not_come_back(money, agent):
    send(agent, UNSURE)
    step = add(money, *checks(money))
    money.delete(f"entries/{money.get('entries')['entries'][0]['id']}")
    send(agent, {})
    undo(money, step)
    assert (checks(money), recorded(money)) == ([], ["Shop"])


def test_a_pending_row_does_not_come_back_when_its_final_row_was_recorded_again(money, agent):
    shops = ("Parking lot", "Cinema")
    send(agent, *[{"description": shop, "status": "pending"} for shop in shops])
    done = send(agent, *[{"description": f"{shop} 7", "if_duplicate": "keep"} for shop in shops])
    assert (checks(money), recorded(money)) == ([], ["Cinema 7", "Parking lot 7"])
    for entry in money.get("entries")["entries"]:
        money.delete(f"entries/{entry['id']}")
    send(agent, {"description": "Parking lot 7"})
    undo(money, done["undo_id"])
    assert (names(money), recorded(money)) == (["Cinema"], ["Parking lot 7"])


def test_a_pending_row_that_the_person_added_does_not_come_back(money, agent):
    pending = {"description": "Parking lot", "status": "pending"}
    send(agent, pending)
    done = send(agent, {"description": "Parking lot 7"})
    send(agent, pending)
    add(money, *checks(money))
    undo(money, done["undo_id"])
    assert (checks(money), recorded(money)) == ([], ["Parking lot"])


@pytest.mark.parametrize("sent_again", [False, True])
def test_a_final_row_does_not_come_back_next_to_its_added_pending_row(money, agent, sent_again):
    pending = {"description": "Parking lot", "status": "pending"}
    send(agent, pending)
    step = send(agent, {"description": "Parking lot 7"})["undo_id"]
    if sent_again:
        send(agent, pending)
    undone = undo(money, step)
    added = add(money, *checks(money))
    refused = money.post(f"actions/{undone}/undo", status=409)
    assert (refused["code"], recorded(money)) == ("duplicate", ["Parking lot"])
    undo(money, added)
    undo(money, undone)
    assert recorded(money) == ["Parking lot 7"]


def test_an_added_pending_row_stops_no_undo_that_leaves_its_final_row_out(money, agent):
    send(agent, {"description": "Parking lot", "status": "pending"})
    step = send(agent, {"description": "Parking lot 7"}, {"description": "Cinema", "amount": "30"})
    final = next(e for e in money.get("entries")["entries"] if e["bank_text"] == "Parking lot 7")
    money.delete(f"entries/{final['id']}")
    undone = undo(money, step["undo_id"])
    add(money, *checks(money))
    undo(money, undone)
    assert (checks(money), recorded(money)) == ([], ["Cinema", "Parking lot"])


def test_a_row_held_back_by_a_later_step_waits_when_that_one_is_undone_too(money, agent):
    send(agent, {"description": "Parking lot", "status": "pending"})
    final = {"description": "Parking lot 7"}
    first = send(agent, final)
    money.delete(f"entries/{money.get('entries')['entries'][0]['id']}")
    second = send(agent, final)
    undo(money, first["undo_id"])
    before = (checks(money), recorded(money))
    assert before == ([], ["Parking lot 7"])
    undone = undo(money, second["undo_id"])
    assert (names(money), recorded(money)) == (["Parking lot"], [])
    undo(money, undone)
    assert (checks(money), recorded(money)) == before


def test_a_pending_row_that_was_sent_again_goes_when_its_final_row_is_back(money, agent):
    pending = {"description": "Parking lot", "status": "pending"}
    send(agent, pending)
    step = send(agent, {"description": "Parking lot 7"})["undo_id"]
    undone = undo(money, step)
    send(agent, pending)
    undo(money, undone)
    assert (checks(money), recorded(money)) == ([], ["Parking lot 7"])


def test_a_pending_row_that_waits_twice_comes_back_once(money, agent):
    pending = {"description": "Parking lot", "status": "pending"}
    send(agent, pending)
    done = send(agent, {"description": "Parking lot 7"})
    send(agent, pending)
    before = checks(money)
    undo(money, done["undo_id"])
    assert (checks(money), recorded(money)) == (before, [])


def test_a_pending_row_waits_again_when_its_final_row_was_there_before(money, agent):
    final = {"description": "Parking lot 7"}
    send(agent, final)
    send(agent, {"description": "Parking lot", "status": "pending"})
    before = (checks(money), recorded(money))
    done = send(agent, final, {"description": "Cinema", "amount": "30"})
    assert checks(money) == []
    check_undo_and_back(money, done["undo_id"], before)


def test_a_pending_row_waits_again_when_the_call_that_took_it_has_no_step(money, agent):
    final = {"description": "Parking lot 7"}
    step = send(agent, final)["undo_id"]
    send(agent, {"description": "Parking lot", "status": "pending"})
    assert "undo_id" not in send(agent, final)
    after = (checks(money), recorded(money))
    assert after == ([], ["Parking lot 7"])
    undone = undo(money, step)
    assert (names(money), recorded(money)) == (["Parking lot"], [])
    undo(money, undone)
    assert (checks(money), recorded(money)) == after


def test_the_newest_question_comes_back(money, agent):
    row = {"description": "Cinema", "amount": "20", "sure": False}
    undone = undo(money, send(agent, {}, row | {"question": "Old?"})["undo_id"])
    send(agent, row | {"question": "New?", "note": "x"})
    before = checks(money)
    step = add(money, *before)
    undo(money, undone)
    undo(money, step)
    assert (checks(money), recorded(money)) == (before, ["Shop"])


def test_a_pending_row_knows_its_final_row_also_after_undoing_an_undo(money, agent):
    send(agent, {"description": "Parking lot", "status": "pending"})
    final = {"description": "Parking lot 7"}
    again = undo(money, undo(money, send(agent, final)["undo_id"]))
    money.delete(f"entries/{money.get('entries')['entries'][0]['id']}")
    send(agent, final)
    undo(money, again)
    assert (checks(money), recorded(money)) == ([], ["Parking lot 7"])


@pytest.fixture
def move(money, make_agent):
    """Two rows of one move wait, and a purchase. By name."""
    asking = make_agent("ask")
    send(asking, MOVE | {"to_account": "Visa", "description": "TO VISA"}, account="Chequing")
    send(asking, MOVE | {"from_account": "Chequing", "description": "PAYMENT"}, {"amount": "20"})
    return {check["row"]["description"]: check for check in checks(money)}


def test_a_row_of_a_move_that_was_there_waits_again_after_undo(money, move):
    start = (checks(money), recorded(money))
    first = add(money, move["TO VISA"])
    before = (checks(money), recorded(money))
    step = add(money, move["PAYMENT"], move["Shop"])
    assert (checks(money), recorded(money)) == ([], ["Shop", "TO VISA"])
    check_undo_and_back(money, step, before)
    check_undo_and_back(money, first, start)


def test_a_row_of_a_move_stays_when_that_move_is_gone(money, move):
    add(money, move["TO VISA"])
    (entry,) = [one for one in money.get("entries")["entries"] if one["bank_text"] == "TO VISA"]
    undone = undo(money, add(money, move["PAYMENT"], move["Shop"]))
    money.delete(f"entries/{entry['id']}")
    undo(money, undone)
    assert (names(money), recorded(money)) == (["PAYMENT"], ["Shop"])


def test_undoing_a_change_of_the_move_leaves_its_other_row_waiting(money, move):
    add(money, move["TO VISA"])
    step = add(money, move["PAYMENT"], move["Shop"])
    (entry,) = [one for one in money.get("entries")["entries"] if one["bank_text"] == "TO VISA"]
    noted = money.patch(f"entries/{entry['id']}", {"note": "x"})["action"]
    undo(money, step)
    before = (checks(money), recorded(money))
    assert names(money) == ["PAYMENT", "Shop"]
    undo(money, noted)
    assert (checks(money), recorded(money)) == before


def test_a_change_can_be_undone_when_the_other_row_is_an_entry_since(money, move):
    add(money, move["TO VISA"])
    step = add(money, move["PAYMENT"], move["Shop"])
    (entry,) = [one for one in money.get("entries")["entries"] if one["bank_text"] == "TO VISA"]
    path = f"entries/{entry['id']}"
    noted = money.patch(path, {"note": "x"})["action"]
    undo(money, step)
    dearer = money.patch(path, {"amount": "600"})["action"]
    add(money, move["PAYMENT"])
    undo(money, dearer)
    undo(money, noted)
    assert (names(money), recorded(money)) == (["Shop"], ["PAYMENT", "TO VISA"])


@pytest.mark.parametrize(
    "change",
    [{"kind": "expense", "account": "Visa"}, {"account": "Savings", "to_account": "Chequing"}],
)
def test_undoing_a_change_of_a_move_still_knows_both_rows(money, agent, change):
    money.post("accounts", {"name": "Savings", "balance": "1", "as_of": "2026-12-01"})
    again = {"if_duplicate": "keep"}
    out = MOVE | {"to_account": "Visa", "description": "TO VISA"}
    back = MOVE | {"from_account": "Chequing", "description": "PAYMENT"}
    send(agent, out, account="Chequing")
    send(agent, back)
    (entry,) = [one for one in money.get("entries")["entries"] if one["bank_text"] == "TO VISA"]
    undo(money, money.patch(f"entries/{entry['id']}", change)["action"])
    assert send(agent, out | again, account="Chequing")["already_there"] == ["1"]
    assert send(agent, back | again)["already_there"] == ["1"]
    assert (checks(money), recorded(money)) == ([], ["TO VISA"])


def test_a_row_can_be_recorded_and_be_the_other_row_of_a_move(money, move):
    payment = move["PAYMENT"]
    first = undo(money, add(money, payment))
    add(money, move["TO VISA"])
    second = undo(money, add(money, payment, move["Shop"]))
    skip(money, payment)
    undo(money, first)
    money.post("checks/answer", {"ids": [payment["id"]], "answer": "restore"})
    undo(money, second)
    assert (checks(money), recorded(money)) == ([], ["PAYMENT", "Shop", "TO VISA"])


@pytest.mark.parametrize("with_shop", [True, False])
def test_both_rows_of_a_move_wait_again_when_the_move_is_undone(money, move, with_shop):
    first = add(money, move["TO VISA"])
    add(money, move["PAYMENT"], *([move["Shop"]] if with_shop else []))
    after = (checks(money), recorded(money))
    undone = undo(money, first)
    assert {"PAYMENT", "TO VISA"} <= set(names(money))
    undo(money, undone)
    assert (checks(money), recorded(money)) == after


def test_the_final_row_of_a_move_can_be_its_other_side(money, move, agent):
    payment = MOVE | {"from_account": "Chequing", "description": "PAYMENT"}
    skip(money, move["Shop"])
    send(agent, payment | {"status": "pending"})
    step = add(money, move["TO VISA"], move["PAYMENT"])
    assert (checks(money), recorded(money)) == ([], ["TO VISA"])
    money.delete(f"entries/{money.get('entries')['entries'][0]['id']}")
    send(agent, payment)
    undo(money, step)
    assert (names(money), recorded(money)) == (["TO VISA"], ["PAYMENT"])


def test_a_row_that_undo_records_again_does_not_wait_too(money, agent):
    send(agent, UNSURE)
    step = add(money, *checks(money))
    undone = undo(money, step)
    send(agent, UNSURE)  # the same row once more, as a new question
    again = undo(money, undone)
    assert (checks(money), recorded(money)) == ([], ["Shop"])
    undo(money, again)
    assert (names(money), recorded(money)) == (["Shop"], [])


def test_undoing_a_deletion_ends_the_question_about_that_row(money, agent):
    send(agent, UNSURE)
    step = add(money, *checks(money))
    gone = money.delete(f"entries/{money.get('entries')['entries'][0]['id']}")
    undo(money, step)
    assert (names(money), recorded(money)) == (["Shop"], [])
    undo(money, gone["action"])
    assert (checks(money), recorded(money)) == ([], ["Shop"])


def test_a_step_from_an_older_version_can_be_undone(money, agent):
    """It does not know what it did to the waiting rows, so these stay as they are."""
    send(agent, UNSURE)
    step = add(money, *checks(money))
    done = send(agent, {"amount": "30"}, UNSURE | {"amount": "40"})
    Action.objects.update(rows_taken=[], rows_asked=[])
    undo(money, step)
    undo(money, done["undo_id"])
    assert ([check["row"]["amount"] for check in checks(money)], recorded(money)) == (["40.00"], [])


PENDING = {"description": "Parking lot", "status": "pending"}
FINAL = {"description": "Parking lot 7"}


def entry_of(money, text):
    return next(e["id"] for e in money.get("entries")["entries"] if e["bank_text"] == text)


def test_undoing_a_deletion_does_not_count_an_added_pending_row_twice(money, agent):
    send(agent, PENDING)
    step = send(agent, FINAL)["undo_id"]
    gone = money.delete(f"entries/{entry_of(money, 'Parking lot 7')}")["action"]
    undo(money, step)
    add(money, *checks(money))
    assert money.post(f"actions/{gone}/undo", status=409)["code"] == "duplicate"
    assert recorded(money) == ["Parking lot"]


def test_a_pending_row_is_not_recorded_again_next_to_its_final_row(money, agent):
    send(agent, PENDING)
    undone = undo(money, add(money, *checks(money)))
    send(agent, FINAL)
    assert money.post(f"actions/{undone}/undo", status=409)["code"] == "duplicate"
    assert recorded(money) == ["Parking lot 7"]


def test_undo_brings_back_two_rows_that_were_both_recorded_before(money, agent):
    """The person added the pending row although its final row was there. That was their choice."""
    send(agent, PENDING)
    send(agent, FINAL)
    send(agent, PENDING)
    add(money, *checks(money))
    both = ["Parking lot", "Parking lot 7"]
    gone = [money.delete(f"entries/{entry_of(money, text)}")["action"] for text in both]
    for action in reversed(gone):
        undo(money, action)
    assert recorded(money) == both


@pytest.fixture
def typed_move(money, make_agent):
    """A move typed by hand. Its bank row waited, and an undone step knew that they are the same."""
    payment = MOVE | {"from_account": "Chequing", "description": "PAYMENT"}
    send(make_agent("ask"), payment)
    typed = {"kind": "transfer", "amount": "500", "account": "Chequing", "to_account": "Visa"}
    money.post("entries", typed | {"date": "2026-12-10"})
    (entry,) = [e["id"] for e in money.get("entries")["entries"] if e["kind"] == "transfer"]
    agent = make_agent()
    step = send(agent, payment, {"description": "Shop", "amount": "21"})["undo_id"]
    assert checks(money) == []
    return agent, payment, entry, undo(money, step)


@pytest.mark.parametrize("change", [{"amount": "600"}, {"date": "2026-11-10"}, {"kind": "expense"}])
def test_redo_leaves_a_move_waiting_that_is_something_else_now(money, typed_move, change):
    agent, payment, entry, undone = typed_move
    whole = {"account": "Visa"} if "kind" in change else {}
    money.patch(f"entries/{entry}", change | whole)
    undo(money, undone)
    assert names(money) == ["PAYMENT"]
    assert "already_there" not in send(agent, payment)


def test_redo_knows_a_move_again_when_only_its_note_was_changed(money, typed_move):
    agent, payment, entry, undone = typed_move
    money.patch(f"entries/{entry}", {"note": "x"})
    undo(money, undone)
    assert checks(money) == []
    assert send(agent, payment)["already_there"] == ["1"]


@pytest.mark.parametrize("undo_first", [False, True])
def test_a_refreshed_pending_row_goes_when_its_final_row_is_back(
    money, agent, freeze_day, undo_first
):
    send(agent, PENDING)
    step = send(agent, FINAL)["undo_id"]
    undone = undo(money, step)
    freeze_day(2026, 12, 27)
    send(agent, PENDING | {"note": "new"})
    before = checks(money)
    again = undo(money, undone)
    assert (checks(money), recorded(money)) == ([], ["Parking lot 7"])
    undo(money, step if undo_first else again)
    assert (checks(money), recorded(money)) == (before, [])


def test_a_pending_row_that_came_back_goes_when_the_deletion_is_undone(money, agent, freeze_day):
    send(agent, PENDING)
    step = send(agent, FINAL)["undo_id"]
    gone = money.delete(f"entries/{entry_of(money, 'Parking lot 7')}")["action"]
    freeze_day(2026, 12, 27)
    undo(money, step)
    assert names(money) == ["Parking lot"]
    undo(money, gone)
    assert (checks(money), recorded(money)) == ([], ["Parking lot 7"])


def test_a_pending_row_that_waited_next_to_its_final_row_still_does(money, agent, freeze_day):
    send(agent, PENDING)
    step = send(agent, FINAL)["undo_id"]
    send(agent, PENDING)
    before = (checks(money), recorded(money))
    assert before[1] == ["Parking lot 7"]
    freeze_day(2026, 12, 27)
    undo(money, undo(money, step))
    assert (checks(money), recorded(money)) == before


def test_undo_leaves_a_question_that_another_agent_of_the_same_name_asked(money, make_agent):
    one, other = make_agent(), make_agent()
    done = send(one, {"amount": "21"}, UNSURE)
    send(other, UNSURE)
    before = checks(money)
    undo(money, done["undo_id"])
    assert (checks(money), recorded(money)) == (before, [])
