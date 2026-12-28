"""scripts/also-update: when one thing changes, what belongs to it changes too."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PAGE = "web/src/pages/plan.tsx"
JOURNEY = "web/e2e/accounts-plan.spec.ts"


def git(folder, *words):
    done = subprocess.run(["git", *words], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def write(folder, name, text):
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)


@pytest.fixture
def project(tmp_path):
    """A branch that starts where main on GitHub is."""
    folder = tmp_path / "project"
    shutil.copytree(SCRIPTS, folder / "scripts")
    write(folder, PAGE, "<Page />")
    write(folder, JOURNEY, "test('plan')")
    write(folder, "src/moneylamp/agents/tools.py", 'TOOLS = {\n    "undo": Tool(undo),\n}\n')
    write(folder, "tests/agent_set/cases.py", "CASES = []")
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.name", "Robin")
    git(folder, "config", "user.email", "robin@example.com")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "start")
    git(folder, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(folder, "switch", "-q", "-c", "issue-12")
    return folder


def check(folder, **environment):
    clean = {k: v for k, v in os.environ.items() if k != "CI"}
    return subprocess.run(
        [folder / "scripts" / "also-update"],
        cwd=folder,
        env=clean | environment,
        capture_output=True,
        text=True,
    )


def test_nothing_to_say_when_nothing_belongs_to_it(project):
    write(project, "src/moneylamp/book/money.py", "x = 1")
    result = check(project)
    assert (result.returncode, result.stdout) == (0, "")


def test_a_page_without_its_journey_is_named_before_it_is_committed(project):
    write(project, PAGE, "<Page new />")
    result = check(project)
    assert result.returncode == 1
    assert PAGE in result.stdout
    assert "web/e2e" in result.stdout


def test_a_page_with_its_journey_passes(project):
    write(project, PAGE, "<Page new />")
    write(project, JOURNEY, "test('new plan')")
    git(project, "commit", "-qam", "feat: a new plan")
    assert check(project).returncode == 0


def test_a_reason_in_a_commit_counts(project):
    write(project, PAGE, "<Page new />")
    git(project, "commit", "-qam", "refactor: a name\n\nNo update: web/e2e - it looks the same")
    assert check(project).returncode == 0


def test_a_reason_must_say_something_about_the_right_file(project):
    write(project, PAGE, "<Page new />")
    git(
        project,
        "commit",
        "-qam",
        "refactor: a name\n\nNo update: web/e2e - because ...\nNo update: SECURITY.md - not needed",
    )
    assert check(project).returncode == 1


def test_only_a_new_or_gone_agent_tool_needs_a_case(project):
    tools = project / "src/moneylamp/agents/tools.py"
    tools.write_text(tools.read_text() + "# a word\n")
    assert check(project).returncode == 0
    tools.write_text(tools.read_text().replace('"undo": Tool(undo),', '"take_back": Tool(undo),'))
    result = check(project)
    assert result.returncode == 1
    assert "tests/agent_set/cases.py" in result.stdout


def test_without_main_it_says_so_and_never_passes_unseen_on_github(project):
    git(project, "update-ref", "-d", "refs/remotes/origin/main")
    here, github = check(project), check(project, CI="true")
    assert here.returncode == 0
    assert "origin/main" in here.stdout
    assert github.returncode == 1


def test_a_file_that_got_another_name_counts_as_changed(project):
    write(project, "src/moneylamp/agents/connections.py", "def connect():\n    return 1\n" * 9)
    write(project, "SECURITY.md", "what an agent can reach")
    git(project, "add", ".")
    git(project, "commit", "-q", "-m", "more")
    git(project, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(project, "mv", "src/moneylamp/agents/connections.py", "src/moneylamp/agents/links.py")
    git(project, "commit", "-q", "-m", "another name")
    assert "SECURITY.md" in check(project).stdout


def test_an_old_copy_of_main_does_not_make_the_work_of_others_yours(project):
    git(project, "update-ref", "refs/remotes/upstream/main", "HEAD")
    write(project, PAGE, "<Page changed by=somebody />")
    git(project, "commit", "-qam", "somebody else")
    git(project, "update-ref", "refs/remotes/origin/main", "HEAD")
    write(project, "note.md", "mine")
    assert check(project).returncode == 0
