"""scripts/private-check: secrets and real financial data stay on this computer."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

# Put together here, so that this file itself passes the check.
CARD = "4532 0151" + " 1283 0366"
KEY = "ghp_" + "a1B2" * 9
AGENT_KEY = "Bearer " + "Zx9_" * 10 + "abc"
PERSON = "robin@" + "a-real-provider.net"


def iban(country="DE", account="100000000123456789"):
    letters = "".join(str(int(c, 36)) for c in f"{account}{country}00")
    return f"{country}{98 - int(letters) % 97:02d}{account}"


def git(folder, *words, **more):
    return subprocess.run(["git", *words], cwd=folder, capture_output=True, text=True, **more)


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "project"
    shutil.copytree(SCRIPTS, folder / "scripts")
    git(folder, "init", "-q", "-b", "main")
    for name, value in {
        "user.name": "Robin",
        "user.email": "robin@example.com",
        "core.hooksPath": "scripts/hooks",
    }.items():
        git(folder, "config", name, value)
    git(folder, "add", ".")
    git(folder, "commit", "-q", "--no-verify", "-m", "start")
    return folder


def check(folder, *words, text=None):
    command = [folder / "scripts" / "private-check", *words]
    return subprocess.run(command, cwd=folder, input=text, capture_output=True, text=True)


def test_a_clean_project_passes(project):
    (project / "note.md").write_text("Robin paid 12.50, order 4532015112830367, robin@example.com")
    result = check(project)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("found", [CARD, KEY, AGENT_KEY, PERSON, iban()])
def test_it_says_where_but_never_repeats_what_it_found(project, found):
    (project / "note.md").write_text(f"First line\nThen {found} here")
    result = check(project)
    assert result.returncode == 1
    assert "note.md:2" in result.stdout
    assert found not in result.stdout


@pytest.mark.parametrize("fine", ["4242 4242 4242 4242", "DE89 3704 0044 0532 0130 00"])
def test_well_known_made_up_numbers_pass(project, fine):
    (project / "note.md").write_text(fine)
    assert check(project).returncode == 0


@pytest.mark.parametrize("name", ["november.csv", "a/Statement.PDF", "backup.zip", "home.png"])
def test_statements_exports_and_loose_pictures_are_stopped(project, name):
    (project / name).parent.mkdir(exist_ok=True)
    (project / name).write_bytes(b"\0made up")
    result = check(project)
    assert result.returncode == 1
    assert name in result.stdout


def test_pictures_have_a_place(project):
    (project / "docs/pictures").mkdir(parents=True)
    (project / "docs/pictures/home.webp").write_bytes(b"\0made up")
    assert check(project).returncode == 0


def test_private_words_of_this_computer(project, tmp_path):
    (tmp_path / "words.txt").write_text("# people\nMargaret\n\nOakbank\n")
    git(project, "config", "moneylamp.private", str(tmp_path))
    (project / "note.md").write_text("Paid from oakbank today")
    result = check(project)
    assert result.returncode == 1
    assert "note.md:1" in result.stdout
    assert "words.txt line 4" in result.stdout
    assert "oakbank" not in result.stdout.lower()


def test_private_words_in_the_name_of_a_file(project, tmp_path):
    (tmp_path / "words.txt").write_text("Oakbank")
    git(project, "config", "moneylamp.private", str(tmp_path))
    (project / "oakbank.md").write_text("nothing here")
    assert check(project).returncode == 1


def test_it_looks_at_everything_from_any_folder(project):
    (project / "note.md").write_text(CARD)
    result = subprocess.run(["../scripts/private-check"], cwd=project / "scripts")
    assert result.returncode == 1


def test_a_text_before_it_is_posted(project):
    assert check(project, "-", text="Coffee 4.50 twice on one day").returncode == 0
    assert check(project, "-", text=f"My card {CARD}").returncode == 1


def test_a_commit_is_stopped_by_what_it_holds(project):
    note = project / "note.md"
    note.write_text(CARD)
    git(project, "add", "note.md")
    note.write_text("clean again, but not added")
    result = git(project, "commit", "-m", "add a note")
    assert result.returncode == 1
    assert "note.md:1" in result.stdout + result.stderr


def test_a_push_is_stopped_by_an_older_commit_or_a_message(project, tmp_path):
    git(tmp_path, "init", "-q", "--bare", "away.git")
    git(project, "remote", "add", "origin", str(tmp_path / "away.git"))
    assert git(project, "push", "-q", "origin", "main").returncode == 0

    (project / "note.md").write_text(CARD)
    git(project, "add", ".")
    git(project, "commit", "--no-verify", "-m", "add a note")
    git(project, "rm", "-q", "note.md")
    git(project, "commit", "-m", "take it out again")
    assert git(project, "push", "origin", "main").returncode == 1

    git(project, "reset", "-q", "--hard", "origin/main")
    git(project, "commit", "--allow-empty", "--no-verify", "-m", f"ask {PERSON}")
    result = git(project, "push", "origin", "main")
    assert result.returncode == 1
    assert "message" in result.stdout + result.stderr
    assert check(project, "--outgoing", text="").returncode == 1, "also by hand, without a push"


def test_people_who_wrote_a_commit_may_be_named(project, tmp_path):
    git(tmp_path, "init", "-q", "--bare", "away.git")
    git(project, "remote", "add", "origin", str(tmp_path / "away.git"))
    message = f"fix: a word\n\nCo-authored-by: Robin <{PERSON}>"
    git(project, "commit", "--allow-empty", "-m", message)
    assert git(project, "push", "origin", "main").returncode == 0
