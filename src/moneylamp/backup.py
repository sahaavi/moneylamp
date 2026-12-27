"""A backup is one file with every table. It fits every later version, on any computer.

The file has the tables as PostgreSQL's own text, and says which version of them it holds.
"""

import json
import logging
import re
import time
import zipfile
import zlib
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from django.conf import settings
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor

from moneylamp.problems import Problem

log = logging.getLogger(__name__)

FORMAT = 1
ABOUT = "about.json"
# Who is signed in stays out, so everybody signs in again after a restore.
LEFT_OUT = {"django_migrations", "django_session", "usersessions_usersession"}
DAILY = re.compile(r"backup-(\d{4}-\d\d)-\d\d\.zip")
DAYS_KEPT = 14
UPDATES_KEPT = 3
NO_BACKUP = "This file is not a backup, or it is damaged."
# What Python says about a damaged file depends on which part of it is damaged.
NOT_READABLE = (
    zipfile.BadZipFile,
    zlib.error,
    EOFError,
    KeyError,
    OSError,
    RuntimeError,
    ValueError,
)


def _tables(cursor) -> dict[str, list[str]]:
    cursor.execute(
        "SELECT table_name, column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' ORDER BY table_name, ordinal_position"
    )
    tables: dict[str, list[str]] = {}
    for table, column in cursor.fetchall():
        if table not in LEFT_OUT:
            tables.setdefault(table, []).append(column)
    return tables


def _copy(table: str, columns: list[str], way: str) -> str:
    names = ", ".join(map(connection.ops.quote_name, columns))
    return f"COPY {connection.ops.quote_name(table)} ({names}) {way}"


def write(target: BinaryIO) -> None:
    """Everything as it is at one moment, while people go on using the app."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        tables = _tables(cursor)
        cursor.execute("SELECT app, name FROM django_migrations ORDER BY id")
        versions = cursor.fetchall()
        cursor.execute(
            "SELECT sequencename, last_value FROM pg_sequences"
            " WHERE schemaname = 'public' AND last_value IS NOT NULL"
        )
        about = {
            "format": FORMAT,
            "made_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "versions": versions,
            "tables": tables,
            "counters": dict(cursor.fetchall()),
        }
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(ABOUT, json.dumps(about))
            for table, columns in tables.items():
                with (
                    archive.open(table, "w", force_zip64=True) as file,
                    cursor.copy(_copy(table, columns, "TO STDOUT")) as rows,
                ):
                    for part in rows:
                        file.write(part)


def save(name: str) -> Path:
    """Gets its name only when it is complete, so half a file never looks like a backup."""
    folder = settings.BACKUP_DIR
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    part, path = folder / f"{name}.part", folder / f"{name}.zip"
    try:
        with part.open("wb") as file:
            write(file)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    _tidy(folder)
    return path


def _tidy(folder: Path) -> None:
    """Keep two weeks, and the first one of every month."""
    daily = sorted(path for path in folder.iterdir() if DAILY.fullmatch(path.name))
    months: set[str] = set()
    for path in daily[:-DAYS_KEPT]:
        month = path.name[len("backup-") :][:7]
        if month in months:
            path.unlink()
        months.add(month)
    for path in sorted(folder.glob("before-update-*.zip"))[:-UPDATES_KEPT]:
        path.unlink()


def _today() -> str:
    return f"{datetime.now(UTC):%Y-%m-%d}"


def last_day() -> str | None:
    """The day of the newest daily backup, for the settings page."""
    if not settings.BACKUP_DIR.is_dir():
        return None
    names = (path.name for path in settings.BACKUP_DIR.iterdir() if DAILY.fullmatch(path.name))
    return max((name[len("backup-") : -len(".zip")] for name in names), default=None)


def save_daily() -> Path:
    return save(f"backup-{_today()}")


def keep_saving(pause: int = 3600) -> None:
    """Runs next to the app for as long as it runs. A failed one is tried again an hour later."""
    while True:
        try:
            if last_day() != _today():
                save_daily()
        except Exception:
            log.exception("The daily backup failed. The next try is in an hour.")
        finally:
            connection.close()
        time.sleep(pause)


def _open(source: BinaryIO) -> tuple[zipfile.ZipFile, dict]:
    try:
        archive = zipfile.ZipFile(source)
        broken = archive.testzip()
        about = json.loads(archive.read(ABOUT))
    except NOT_READABLE as error:
        raise Problem(NO_BACKUP) from error
    if broken:
        raise Problem("This backup is damaged. Try an older one.")
    return archive, about


def _migrate(versions: set[tuple[str, str]] | None = None) -> None:
    """Make the tables of these versions, or of the newest ones."""
    executor = MigrationExecutor(connection)
    graph = executor.loader.graph
    if versions is None:
        executor.migrate(graph.leaf_nodes())
        return
    if versions - set(graph.nodes):
        raise Problem("This backup is from a newer version. Update the app first.")
    has_next = {parent.key for key in versions for parent in graph.node_map[key].parents}
    last = [key for key in versions if key not in has_next]
    executor.migrate(sorted(last))


def put_back(source: BinaryIO) -> str:
    """Replace everything with what is in the backup, or change nothing. Says when it was made."""
    archive, about = _open(source)
    if about["format"] != FORMAT:
        raise Problem("This backup is from a newer version. Update the app first.")
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("DROP SCHEMA public CASCADE")
        cursor.execute("CREATE SCHEMA public")
        _migrate({(app, name) for app, name in about["versions"]})
        tables = _tables(cursor)
        # The names in the file become part of a command, so only names of our own get through.
        if any(
            set(columns) - set(tables.get(name, ())) for name, columns in about["tables"].items()
        ):
            raise Problem(NO_BACKUP)
        names = ", ".join(map(connection.ops.quote_name, tables))
        cursor.execute(f"TRUNCATE {names} CASCADE")
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")  # the tables come in any order
        for table, columns in about["tables"].items():
            with (
                archive.open(table) as file,
                cursor.copy(_copy(table, columns, "FROM STDIN")) as rows,
            ):
                while part := file.read(1 << 16):
                    rows.write(part)
        for name, value in about["counters"].items():
            cursor.execute(
                "SELECT setval(%s::regclass, %s)", [connection.ops.quote_name(name), value]
            )
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # every rule holds, before going on
        _migrate()
    return about["made_at"]
