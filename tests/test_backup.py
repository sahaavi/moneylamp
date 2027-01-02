"""A backup brings back every row, or changes nothing."""

import io
import json
import zipfile
import zoneinfo
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from conftest import send_mcp
from moneylamp import backup
from moneylamp.book.models import Book, Entry
from moneylamp.people.models import User
from moneylamp.problems import Problem

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def folder(settings, tmp_path):
    settings.BACKUP_DIR = tmp_path / "backups"
    return settings.BACKUP_DIR


def everything():
    """Every row of every table, as text."""
    file = io.BytesIO()
    backup.write(file)
    with zipfile.ZipFile(file) as archive:
        about = json.loads(archive.read(backup.ABOUT))
        rows = {name: sorted(archive.read(name).splitlines()) for name in about["tables"]}
        return rows, about["counters"]


def changed(path, **changes):
    """The same backup with another description."""
    with zipfile.ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    files[backup.ABOUT] = json.dumps(json.loads(files[backup.ABOUT]) | changes).encode()
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return file


def test_a_full_book_comes_back_exactly(folder, capsys):
    call_command("sample_data", shared=True)
    Session.objects.create(session_key="here", session_data="", expire_date="2030-01-01T00:00Z")
    before = everything()
    assert len(before[0]["book_entry"]) > 200
    call_command("backup")
    path = next(folder.iterdir())
    assert backup.last_day() in path.name

    User.objects.filter(email="sam@example.com").update(email="other@example.com")
    with pytest.raises(CommandError, match="--replace"):
        call_command("restore", path.name)
    call_command("restore", path.name, replace=True)
    assert everything() == before
    assert not Session.objects.exists()
    assert "before-restore" in capsys.readouterr().out
    # The rule in the database is back too, and new rows get new numbers.
    user = User.objects.create_user("new@example.com", "a made-up password")
    assert user.pk == before[1]["people_user_id_seq"] + 1
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_trigger WHERE tgname = 'book_entry_balances'")
        assert cursor.fetchone() == (1,)


def test_a_removed_agent_does_not_come_back(folder, book, make_agent, capsys):
    call = make_agent()
    path = backup.save_daily()
    call.agent.delete()
    call_command("restore", path.name, replace=True)
    assert "Connect your AI agents again" in capsys.readouterr().out
    assert send_mcp({"method": "ping"}, call.token).status_code == 401


def test_a_new_computer_needs_no_replace(folder):
    User.objects.create_user("robin@example.com", "a made-up password")
    path = backup.save_daily()
    User.objects.all().delete()
    call_command("restore", str(path))
    assert User.objects.get().check_password("a made-up password")


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"format": 2}, "newer version"),
        ({"versions": [["book", "0999_from_the_future"]]}, "newer version"),
        ({"tables": {"people_user": ["email"]}}, None),
        # A made-up name must not become part of a command to the database.
        ({"tables": {'"book_rate" (id) FROM PROGRAM \'id\' --"': ["id"]}}, "not a backup"),
        ({"tables": {"book_rate": ['"id") FROM PROGRAM \'id\' --"']}}, "not a backup"),
        ({"tables": {"django_session": ["session_key"]}}, "not a backup"),
    ],
)
def test_a_backup_that_does_not_fit_changes_nothing(changes, words):
    User.objects.create_user("robin@example.com", "a made-up password")
    before, file = everything(), changed(backup.save_daily(), **changes)
    with pytest.raises(Problem if words else Exception, match=words):
        backup.put_back(file)
    assert everything() == before


def test_a_damaged_file_is_refused(folder):
    path = backup.save_daily()
    content = bytearray(path.read_bytes())
    content[len(content) // 3] ^= 0xFF
    for damaged in (bytes(content), content[:-200], b"hello"):
        path.write_bytes(damaged)
        with pytest.raises(CommandError, match="Nothing was changed"):
            call_command("restore", path.name)


def test_damage_anywhere_never_passes_as_a_good_file(folder):
    good = backup.save_daily().read_bytes()
    made_at, tables = (backup._open(io.BytesIO(good))[1][key] for key in ("made_at", "tables"))
    refused = 0
    for place in range(0, len(good), 41):
        content = bytearray(good)
        content[place] ^= 0xFF
        try:
            about = backup._open(io.BytesIO(content))[1]
        except Problem:
            refused += 1
        else:  # a part that does not matter, such as the time of a file in the zip
            assert (about["made_at"], about["tables"]) == (made_at, tables)
    assert refused > 10


def test_old_backups_make_room(folder):
    folder.mkdir()
    days = [f"2026-{month:02}-{day:02}" for month in (10, 11, 12) for day in range(1, 29)]
    for day in days:
        (folder / f"backup-{day}.zip").touch()
    (folder / "holiday.zip").touch()
    for number in range(5):
        (folder / f"before-update-{number}.zip").touch()
    path = backup.save("before-update-9")
    kept = {file.name for file in folder.iterdir()}
    daily = {name for name in kept if name.startswith("backup-")}
    assert daily == {f"backup-2026-{m}-01.zip" for m in (10, 11, 12)} | {
        f"backup-{day}.zip" for day in days[-14:]
    }
    assert kept - daily == {"holiday.zip", "before-update-3.zip", "before-update-4.zip", path.name}


def test_it_is_saved_once_a_day_and_tried_again_after_a_failure(folder, monkeypatch):
    tries = []

    def save_daily():
        tries.append(1)
        if len(tries) == 1:
            raise OSError("The disk is full")
        folder.mkdir()
        (folder / f"backup-{backup._today()}.zip").touch()

    class Enough(Exception):
        pass

    def sleep(seconds):
        if len(pauses := sleep.__dict__.setdefault("pauses", [])) == 3:
            raise Enough
        pauses.append(seconds)

    monkeypatch.setattr(backup, "save_daily", save_daily)
    monkeypatch.setattr(backup.time, "sleep", sleep)
    with pytest.raises(Enough):
        backup.keep_saving()
    assert len(tries) == 2


@pytest.fixture
def old_zone_name(tmp_path):
    """Python knows this name on many computers, and PostgreSQL does not. Here on every computer."""
    places = zoneinfo.TZPATH
    source = next(path for place in places if (path := Path(place, "Asia/Kolkata")).exists())
    (tmp_path / "Asia").mkdir()
    (tmp_path / "Asia/Calcutta").write_bytes(source.read_bytes())
    zoneinfo.reset_tzpath([tmp_path, *places])
    yield
    zoneinfo.reset_tzpath(places)


@pytest.mark.parametrize(
    ("zone", "hour", "day"), [("America/Vancouver", 3, 26), ("Asia/Calcutta", 20, 28)]
)
def test_what_was_there_before_an_update_gets_the_day_of_recording(
    api, monkeypatch, old_zone_name, zone, hour, day
):
    """At these hours it is another day there than where the server counts."""
    now = datetime(2026, 12, 27, hour, tzinfo=UTC)
    monkeypatch.setattr("django.utils.timezone.now", lambda: now)
    api.put("book", {"name": "Robin", "home_currency": "CAD", "time_zone": zone})
    api.post("accounts", {"name": "Chequing"})
    coffee = {"kind": "expense", "account": "Chequing", "amount": "5", "date": "2026-12-20"}
    api.post("entries", coffee)
    now += timedelta(days=3)
    api.patch(f"entries/{Entry.objects.get().pk}", {"amount": "6"})
    file = io.BytesIO()
    try:
        MigrationExecutor(connection).migrate([("book", "0010_rows_to_check")])
        backup.write(file)
    finally:
        call_command("migrate", verbosity=0)
    assert Entry.objects.get().recorded_on == date(2026, 12, day)
    backup.put_back(file)
    assert Entry.objects.get().recorded_on == date(2026, 12, day)


def test_a_time_zone_that_this_computer_does_not_know_stops_nobody(api, make_book, make_api):
    """It can come with a backup from another computer. The other books have nothing to do with it."""
    api.post("accounts", {"name": "Chequing", "balance": "50"})
    make_api(make_book("Alex").user).post("accounts", {"name": "Savings", "balance": "70"})
    Book.objects.filter(name="Robin").update(time_zone="Asia/Nowhere")
    file = io.BytesIO()
    try:
        MigrationExecutor(connection).migrate([("book", "0010_rows_to_check")])
        backup.write(file)
    finally:
        call_command("migrate", verbosity=0)
    backup.put_back(file)
    assert [entry.recorded_on for entry in Entry.objects.all()] == [date(2026, 12, 26)] * 2


def test_prepare_saves_everything_before_an_update(folder, monkeypatch, capsys):
    User.objects.create_user("robin@example.com", "a made-up password")
    call_command("prepare")
    assert not folder.exists()
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM django_migrations WHERE app = 'sessions'")
        cursor.execute("DROP TABLE django_session")
    call_command("prepare")
    assert next(folder.iterdir()).name.startswith("before-update-")
    assert not Session.objects.exists()


def test_the_first_person_needs_a_link_when_others_can_reach_the_app(client, settings, capsys):
    call_command("prepare")
    assert "http://localhost:8080\n" in capsys.readouterr().out
    assert client.get("/api/me").json()["can_sign_up"]

    settings.ON_THIS_COMPUTER, settings.APP_URL = False, "https://money.example.com"
    assert client.get("/api/me").json() | {"needs_link": True, "can_sign_up": False} == (
        client.get("/api/me").json()
    )
    call_command("prepare")
    first = capsys.readouterr().out.split("#invite=")[1].split()[0]
    call_command("prepare")
    second = capsys.readouterr().out.split("#invite=")[1].split()[0]
    token = client.get("/api/me") and client.cookies["csrftoken"].value

    def join(link):
        headers = {"X-CSRFToken": token}
        body = json.dumps({"token": link})
        return client.post(
            "/api/invites/accept", body, content_type="application/json", headers=headers
        )

    assert join(first).status_code == 400
    assert join(second).status_code == 200
    seen = client.get("/api/me").json()
    assert (seen["can_sign_up"], seen["invited"], seen["needs_link"]) == (True, False, False)
