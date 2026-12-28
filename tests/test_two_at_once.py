"""Two calls at the same moment must behave like one after the other."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from django.core.files import locks
from django.db import connection

from conftest import ONE_RUN
from moneylamp.book.models import Action, Entry

JSON = "application/json"


def at_once(*calls):
    def run(call):
        try:
            return call()
        finally:
            connection.close()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


@pytest.mark.django_db(transaction=True)
def test_two_taps_record_once_and_two_undos_undo_once(make_book, make_api):
    user = make_book().user
    api = make_api(user)
    api.post("accounts", {"name": "Visa", "kind": "card", "balance": "10"})
    lunch = {"amount": "12.50", "account": "Visa", "request_id": "one-tap"}
    taps = at_once(*[lambda: make_api(user).post("entries", lunch)] * 4)
    assert len({entry["id"] for entry in taps}) == 1
    assert Entry.objects.filter(kind="expense").count() == 1

    path = f"actions/{taps[0]['action']}/undo"
    undos = at_once(*[lambda: make_api(user).post(path)] * 4)
    assert len({undo["action"] for undo in undos}) == 1
    assert Action.objects.filter(kind="undo").count() == 1
    assert api.get("accounts")["accounts"][0]["balance"] == "10.00"


@pytest.mark.django_db(transaction=True)
def test_two_people_split_at_the_same_moment(make_book, make_api):
    robin, sam = make_book("Robin").user, make_book("Sam").user
    group = make_api(robin).post("groups", {"name": "Flat", "people": ["Sam"]})
    path = f"groups/{group['id']}/people/{group['people'][1]['id']}/invite"
    token = make_api(robin).post(path)["link"].split("=")[1]
    guest = make_api(sam)
    guest.post("invites/accept", {"token": token})
    joined = at_once(*[lambda: make_api(sam).client.post("/api/groups/join", {}, JSON)] * 3)
    assert sorted(answer.status_code for answer in joined) == [200, 404, 404]
    for user in (robin, sam):
        make_api(user).post("accounts", {"name": "Chequing", "balance": "100"})

    def add(user):
        dinner = {"amount": "10.00", "account": "Chequing", "split": {}}
        return lambda: make_api(user).post("entries", dinner)

    at_once(*[add(robin), add(sam), add(robin), add(sam), add(robin)])
    balances = [make_api(user).get("groups")["groups"][0]["balance"] for user in (robin, sam)]
    assert balances == ["5.00", "-5.00"]
    assert Entry.objects.filter(copy_of__isnull=False).count() == 5


def test_a_second_test_run_in_this_folder_waits():
    """A session that was cut off can leave its tests running. Both would use the same database."""
    with ONE_RUN.open("a") as file:
        assert not locks.lock(file, locks.LOCK_EX | locks.LOCK_NB)
