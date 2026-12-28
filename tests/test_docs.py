"""What the documents and the project say about themselves must be true."""

import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = sorted(ROOT / name for name in subprocess.run(
    ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.md"],
    cwd=ROOT, capture_output=True, text=True, check=True,
).stdout.split())  # fmt: skip

# Set by the image or the tests, not by the people who run the app.
INSIDE_THE_IMAGE = {"BACKUP_DIR", "DATA_DIR", "SECRET_KEY", "WEB_DIR"}


def title_link(title: str) -> str:
    """The link GitHub makes for a title."""
    return re.sub(r"[^\w\- ]", "", title.lower()).strip().replace(" ", "-")


def titles(path: Path) -> set[str]:
    lines = re.sub(r"```.*?```", "", path.read_text(), flags=re.DOTALL).splitlines()
    return {title_link(line.lstrip("#")) for line in lines if line.startswith("#")}


def test_the_version_is_the_same_everywhere():
    lock = json.loads((ROOT / "web/package-lock.json").read_text())
    packages = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    versions = {
        "pyproject.toml": tomllib.loads((ROOT / "pyproject.toml").read_text())["project"][
            "version"
        ],
        "uv.lock": next(p["version"] for p in packages if p["name"] == "moneylamp"),
        "web/package.json": json.loads((ROOT / "web/package.json").read_text())["version"],
        "web/package-lock.json": lock["version"],
        "web/package-lock.json, packages": lock["packages"][""]["version"],
    }
    assert len(set(versions.values())) == 1, versions


def test_the_install_guide_names_every_setting():
    settings = (ROOT / "src/moneylamp/settings.py").read_text()
    compose = (ROOT / "compose.yaml").read_text()
    names = set(re.findall(r'environ\.get\("([A-Z_]+)"', settings))
    names |= set(re.findall(r"\$\{([A-Z_]+)", compose))
    names = {n for n in names if n not in INSIDE_THE_IMAGE and not n.startswith("POSTGRES_")}
    guide = (ROOT / "docs/install.md").read_text()
    assert {n for n in names if f"| `{n}` |" not in guide} == set()


@pytest.mark.parametrize("path", DOCS, ids=lambda path: path.name)
def test_links_lead_somewhere(path):
    for link in re.findall(r"\]\(([^)\s]+)\)", path.read_text()):
        if re.match(r"[a-z]+:", link):
            continue
        name, _, title = link.partition("#")
        target = path.parent / name if name else path
        assert target.exists(), link
        assert not title or title in titles(target), link


@pytest.mark.parametrize("path", DOCS, ids=lambda path: path.name)
def test_commands_exist(path):
    text = path.read_text()
    own = {p.stem for p in (ROOT / "src").rglob("management/commands/*.py")}
    tasks = json.loads((ROOT / "web/package.json").read_text())["scripts"]
    for script in re.findall(r"\bscripts/[\w-]+", text):
        assert (ROOT / script).exists() or (ROOT / "web" / script).exists(), script
    assert set(re.findall(r"manage\.py (\w+)", text)) <= own
    assert set(re.findall(r"npm --prefix web run (\w+)", text)) <= set(tasks)


def test_files_and_folders_that_are_named_exist():
    for path in DOCS:
        for name in re.findall(
            r"`((?:src|web|docs|tests|scripts|\.github)/[\w./-]+)`", path.read_text()
        ):
            assert (ROOT / name).exists(), f"{path.name}: {name}"


def test_every_label_of_a_form_is_explained():
    forms = "".join(p.read_text() for p in (ROOT / ".github/ISSUE_TEMPLATE").glob("*.yml"))
    labels = set(re.findall(r"^labels: \[(\w+)\]", forms, re.MULTILINE))
    guide = (ROOT / "docs/maintaining.md").read_text()
    assert {name for name in labels if f"| `{name}` |" not in guide} == set()


def test_the_instructions_for_agents_stay_short():
    assert len((ROOT / "AGENTS.md").read_text().splitlines()) <= 80
