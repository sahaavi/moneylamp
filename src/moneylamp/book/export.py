"""Everything that was recorded, as one table for a spreadsheet."""

import csv
import io
from collections.abc import Iterator
from typing import Any

from moneylamp.book.entries import describe
from moneylamp.book.models import Book

COLUMNS = (
    "date",
    "kind",
    "name",
    "category",
    "amount",
    "currency",
    "account",
    "home_amount",
    "your_part",
    "to_account",
    "to_amount",
    "to_currency",
    "event",
    "note",
    "bank_text",
)
OUT = {"expense", "transfer"}


def _safe(value: Any) -> Any:
    """A name that starts like a formula would run in a spreadsheet, so it is marked as text."""
    is_text = isinstance(value, str) and value[:1] in tuple("=+-@\t\r")
    return f"'{value}" if is_text else value


def _rows(entry: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """One row per entry, or per category when it is split. Money out has a minus."""
    minus = "-" if entry["kind"] in OUT else ""
    row = {name: _safe(entry.get(name)) for name in COLUMNS} | {"name": _safe(entry["merchant"])}
    lines = entry.get("lines", [])
    if "split" in entry and lines:
        row["your_part"] = minus + lines[0]["amount"]
    if len(lines) < 2:
        amounts = {"amount": minus + entry["amount"]}
        if "home_amount" in entry:
            amounts["home_amount"] = minus + entry["home_amount"]
        yield row | amounts
        return
    for line in lines:
        yield row | {
            "category": _safe(line["category"]),
            "amount": minus + line["amount"],
            "home_amount": line.get("home_amount") and minus + line["home_amount"],
        }


def as_csv(book: Book) -> str:
    file = io.StringIO()
    writer = csv.DictWriter(file, COLUMNS)
    writer.writeheader()
    entries = book.entries.filter(deleted=False).order_by("date", "pk")
    for entry in describe(book, list(entries)):
        writer.writerows(_rows(entry))
    return file.getvalue()
