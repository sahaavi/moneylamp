import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection
from django.test import Client

from moneylamp.book.models import Book, Category
from moneylamp.people.models import User

SIGN_UP = "/_allauth/browser/v1/auth/signup"
SIGN_IN = "/_allauth/browser/v1/auth/login"
PASSWORD = "correct horse battery"


def sign_up(client, email, password=PASSWORD):
    body = json.dumps({"email": email, "password": password})
    return client.post(SIGN_UP, body, content_type="application/json").status_code


@pytest.mark.django_db
def test_the_first_person_signs_up_and_sets_up_in_the_browser(make_api):
    api = make_api()
    new = {"signed_in": False, "can_sign_up": True, "invited": False, "needs_link": False}
    assert api.get("me") == new
    assert sign_up(api.client, "robin@example.com") == 200
    assert api.get("me") == {
        "signed_in": True,
        "email": "robin@example.com",
        "book": None,
        "invitation": None,
        "last_backup": None,
    }
    setup = {"name": "Robin", "home_currency": "eur", "time_zone": "Europe/Paris"}
    assert api.post("setup", setup)["home_currency"] == "EUR"
    assert api.get("me")["book"]["name"] == "Robin"
    assert Category.objects.filter(book__user__email="robin@example.com").count() > 15
    assert api.post("setup", setup, status=409)["code"] == "exists"


@pytest.mark.django_db
def test_nobody_else_can_sign_up_without_an_invite(book, make_api):
    stranger = make_api()
    assert stranger.get("me")["can_sign_up"] is False
    assert sign_up(stranger.client, "stranger@example.com") == 403
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_an_invite_link_works_once(book, api, make_api):
    group = api.post("groups", {"name": "Flat", "people": ["Sam"]})
    path = f"groups/{group['id']}/people/{group['people'][1]['id']}/invite"
    link = api.post(path)["link"]
    token = link.split("#invite=")[1]
    friend, second = make_api(), make_api()
    friend.post("invites/accept", {"token": token})
    seen = friend.get("me")
    assert (seen["can_sign_up"], seen["invited"]) == (True, True)
    second.post("invites/accept", {"token": token})
    assert sign_up(friend.client, "sam@example.com") == 200
    assert sign_up(second.client, "alex@example.com") == 403
    make_api().post("invites/accept", {"token": token}, status=400)
    make_api().post("invites/accept", {"token": "guess"}, status=400)


@pytest.mark.django_db(transaction=True)
def test_two_people_cannot_both_be_first():
    def attempt(number):
        try:
            return sign_up(Client(), f"person{number}@example.com")
        finally:
            connection.close()

    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(attempt, range(4)))
    assert sorted(answers) == [200, 403, 403, 403]
    assert User.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"home_currency": "XYZ"}, "home_currency"),
        ({"time_zone": "Mars/Base"}, "time_zone"),
        ({"name": " "}, "name"),
    ],
)
def test_setup_explains_what_is_wrong(make_api, change, field):
    user = User.objects.create_user("robin@example.com", PASSWORD)
    data = {"name": "Robin", "home_currency": "USD", "time_zone": "UTC"} | change
    assert make_api(user).post("setup", data, status=400)["field"] == field
    assert not Book.objects.exists()


@pytest.mark.django_db
def test_wrong_passwords_are_slowed_down(book):
    client = Client()
    body = json.dumps({"email": book.user.email, "password": "wrong"})
    answers = [client.post(SIGN_IN, body, content_type="application/json") for _ in range(12)]
    codes = [answer.json()["errors"][0]["code"] for answer in answers]
    assert codes[0] == "email_password_mismatch"
    assert codes[-1] == "too_many_login_attempts"
    right = json.dumps({"email": book.user.email, "password": "a made-up password"})
    late = client.post(SIGN_IN, right, content_type="application/json")
    assert late.status_code == 400  # the lock-out also holds for the right password


@pytest.mark.django_db
def test_other_sites_cannot_use_a_signed_in_browser(book):
    client = Client(enforce_csrf_checks=True)
    client.force_login(book.user)
    assert client.post("/api/groups", content_type="application/json").status_code == 403
    assert (
        client.post("/api/invites/accept", "{}", content_type="application/json").status_code == 403
    )


@pytest.mark.django_db
def test_signed_out_people_get_nothing(client):
    assert client.post("/api/setup", "{}", content_type="application/json").status_code == 401
    assert client.post("/api/groups").status_code == 401


def test_the_email_is_not_a_password(client, db):
    assert sign_up(client, "robin@example.com", password="robin@example.com") == 400
    assert not User.objects.exists()


@pytest.mark.django_db
def test_a_new_person_connects_an_agent_without_typing_the_password_again(make_api):
    api = make_api()
    sign_up(api.client, "robin@example.com")
    api.post("setup", {"name": "Robin", "home_currency": "EUR", "time_zone": "Europe/Paris"})
    assert api.post("agents", {"name": "Claude"})["token"]
