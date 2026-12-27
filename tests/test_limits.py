"""The app stays small on purpose. Raising a limit needs the owner's yes."""

import ast
import re
from pathlib import Path

from django.apps import apps

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "moneylamp"
MAX_CODE_LINES = 15_000
MAX_TEST_LINES = 18_000
MAX_TABLES = 25
MAX_FUNCTION_LINES = 80
MAX_FILE_LINES = 600


def python_files(folder: Path) -> list[Path]:
    return [path for path in folder.rglob("*.py") if "migrations" not in path.parts]


def line_count(paths) -> int:
    return sum(len(path.read_text().splitlines()) for path in paths)


def test_code_and_tests_stay_small():
    assert line_count(python_files(SOURCE)) <= MAX_CODE_LINES
    assert line_count(python_files(ROOT / "tests")) <= MAX_TEST_LINES


def test_files_and_functions_stay_small():
    for path in python_files(SOURCE):
        assert line_count([path]) <= MAX_FILE_LINES, path
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef):
                assert node.end_lineno - node.lineno < MAX_FUNCTION_LINES, f"{path}: {node.name}"


def test_tables_stay_few():
    own = [m for m in apps.get_models(include_auto_created=True) if "moneylamp" in m.__module__]
    assert len(own) <= MAX_TABLES


def test_one_database_trigger():
    text = "".join(path.read_text() for path in SOURCE.rglob("migrations/*.py"))
    assert len(re.findall(r"CREATE\s+(?:CONSTRAINT\s+)?TRIGGER", text, re.IGNORECASE)) <= 1


def test_no_import_cycles():
    def module(path: Path) -> str:
        parts = path.relative_to(ROOT / "src").with_suffix("").parts
        return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)

    names = {module(path): path for path in python_files(SOURCE)}
    graph = {}
    for name, path in names.items():
        found = set()
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                found |= {node.module, *(f"{node.module}.{alias.name}" for alias in node.names)}
        graph[name] = {target for target in found if target in names and target != name}

    done: set[str] = set()

    def visit(name: str, trail: tuple[str, ...]) -> None:
        assert name not in trail, " -> ".join((*trail, name))
        if name not in done:
            for target in graph[name]:
                visit(target, (*trail, name))
            done.add(name)

    for name in graph:
        visit(name, ())


def test_old_words_are_gone():
    for path in python_files(SOURCE):
        assert "household" not in path.read_text().lower(), path
