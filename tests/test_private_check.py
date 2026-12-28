"""scripts/private-check: secrets and real financial data stay on this computer."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

# Put together here, so that this file itself passes the check.
CARD = "4532 0151" + " 1283 0366"
KEY = "ghp_" + "a1B2" * 9
AGENT_KEY = "Bearer " + "Zx9_" * 10 + "abc"
SHOP_KEY = "sk_" + "live_" + "a1B2" * 7
MAP_KEY = "AIza" + "Sy_x4" * 7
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
    }.items():
        git(folder, "config", name, value)
    for file in (*(SCRIPTS / "hooks").iterdir(), SCRIPTS / "private-check"):
        shutil.copy(file, folder / ".git" / "hooks")  # as scripts/start does
    git(folder, "add", ".")
    git(folder, "commit", "-q", "--no-verify", "-m", "start")
    return folder


@pytest.fixture
def pushed(project, tmp_path):
    """The same project, already on GitHub."""
    git(tmp_path, "init", "-q", "--bare", "away.git")
    git(project, "remote", "add", "origin", str(tmp_path / "away.git"))
    assert git(project, "push", "-q", "origin", "main").returncode == 0
    return project


def check(folder, *words, text=None):
    command = [folder / "scripts" / "private-check", *words]
    return subprocess.run(command, cwd=folder, input=text, capture_output=True, text=True)


def test_a_clean_project_passes(project):
    (project / "note.md").write_text("Robin paid 12.50, order 4532015112830367, robin@example.com")
    result = check(project)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("found", [CARD, KEY, AGENT_KEY, SHOP_KEY, MAP_KEY, PERSON, iban()])
def test_it_says_where_but_never_repeats_what_it_found(project, found):
    (project / "note.md").write_text(f"First line\nThen {found} here")
    result = check(project)
    assert result.returncode == 1
    assert "note.md:2" in result.stdout
    assert found not in result.stdout


def in_fours(text):
    return " ".join(text[i : i + 4] for i in range(0, len(text), 4))


BELGIAN = iban("BE", "539007547034")


@pytest.mark.parametrize(
    "text",
    [
        f"My card is {CARD}.",
        f"card_{CARD.replace(' ', '')}",
        CARD.replace(" ", "\u00a0"),
        f"Send it to {in_fours(BELGIAN)} EUR 20",
        f"iban={BELGIAN.lower()}",
        f"{iban()}EUR",
    ],
)
def test_numbers_as_people_really_write_them(project, text):
    assert check(project, "-", text=text).returncode == 1


@pytest.mark.parametrize("encoding", ["utf-16", "latin-1"])
def test_a_text_from_another_program(project, tmp_path, encoding):
    (tmp_path / "words.txt").write_text("Zoë")
    git(project, "config", "moneylamp.private", str(tmp_path))
    (project / "note.md").write_bytes("Lunch with Zoë".encode(encoding))
    assert "note.md:1" in check(project).stdout


def test_what_it_cannot_read_does_not_pass_as_clean(project):
    (project / "note.bin").write_bytes(b"\0\1\2")
    result = check(project)
    assert result.returncode == 1
    assert "note.bin" in result.stdout


@pytest.mark.parametrize("fine", ["4242 4242 4242 4242", "DE89 3704 0044 0532 0130 00", "a@2x.png"])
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
    (project / "oakbank_november.md").write_text("nothing here")
    assert check(project).returncode == 1


def test_an_odd_name_or_a_project_inside_the_project_is_no_crash(project):
    odd = os.fsencode(project) + b"/caf\xe9.md"
    with open(odd, "w") as file:
        file.write(CARD)
    git(project, "add", ".")
    result = git(project, "commit", "-m", "an odd name")
    assert ".md:1" in result.stderr
    assert "Traceback" not in result.stderr
    os.remove(odd)
    git(project, "init", "-q", "inside")
    more = ("-c", "user.name=Robin", "-c", "user.email=robin@example.com")
    git(project / "inside", *more, "commit", "--allow-empty", "-m", "start")
    git(project, "add", "--all")
    result = git(project, "commit", "-m", "a project inside")
    assert result.returncode == 1
    assert "inside" in result.stderr
    assert "Traceback" not in result.stderr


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


def test_a_push_is_stopped_by_an_older_commit_or_a_message(pushed):
    (pushed / "note.md").write_text(CARD)
    git(pushed, "add", ".")
    git(pushed, "commit", "--no-verify", "-m", "add a note")
    git(pushed, "rm", "-q", "note.md")
    git(pushed, "commit", "-m", "take it out again")
    assert git(pushed, "push", "origin", "main").returncode == 1

    git(pushed, "reset", "-q", "--hard", "origin/main")
    git(pushed, "commit", "--allow-empty", "--no-verify", "-m", f"ask {PERSON}")
    result = git(pushed, "push", "origin", "main")
    assert result.returncode == 1
    assert "message" in result.stdout + result.stderr
    assert check(pushed, "--outgoing", text="").returncode == 1, "also by hand, without a push"


def test_a_push_is_stopped_by_what_only_a_merge_holds(pushed):
    git(pushed, "switch", "-q", "-c", "side")
    git(pushed, "commit", "-q", "--allow-empty", "-m", "side")
    git(pushed, "switch", "-q", "main")
    git(pushed, "commit", "-q", "--allow-empty", "-m", "main")
    git(pushed, "merge", "-q", "--no-commit", "--no-ff", "side")
    (pushed / "note.md").write_text(CARD)
    git(pushed, "add", ".")
    git(pushed, "commit", "--no-verify", "-m", "merge")
    assert git(pushed, "push", "origin", "main").returncode == 1


def test_a_push_is_stopped_by_the_words_of_a_tag_or_the_name_of_a_branch(pushed):
    git(pushed, "tag", "-a", "v9", "-m", f"paid with {CARD}")
    assert git(pushed, "push", "origin", "v9").returncode == 1
    git(pushed, "tag", "-a", "v10", "-m", "a clean one")
    assert git(pushed, "push", "origin", "v10").returncode == 0
    result = git(pushed, "push", "origin", f"HEAD:refs/heads/ask-{PERSON}")
    assert result.returncode == 1
    assert PERSON not in result.stderr.split("error:")[0]


def test_what_only_a_private_copy_has_is_still_new_to_github(pushed, tmp_path):
    git(tmp_path, "init", "-q", "--bare", "private.git")
    git(pushed, "remote", "add", "private", str(tmp_path / "private.git"))
    (pushed / "note.md").write_text(CARD)
    git(pushed, "add", ".")
    git(pushed, "commit", "--no-verify", "-m", "add a note")
    git(pushed, "push", "--no-verify", "private", "main")
    assert git(pushed, "push", "origin", "main").returncode == 1


def test_people_who_wrote_a_commit_may_be_named(pushed):
    message = "fix: a word\n\nCo-authored-by: Robin"
    git(pushed, "commit", "--allow-empty", "-m", f"{message} <{PERSON}>")
    assert git(pushed, "push", "origin", "main").returncode == 0
    git(pushed, "commit", "--allow-empty", "--no-verify", "-m", f"{message} {CARD} <{PERSON}>")
    assert git(pushed, "push", "origin", "main").returncode == 1
