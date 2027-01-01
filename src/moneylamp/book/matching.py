"""Finds out whether a statement row is already recorded."""

import hashlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from moneylamp.book.drafts import Draft, Side, merchant_key
from moneylamp.book.models import Account, Book, Entry, HeldRow, Posting

SAME_DAYS = 3
MOVE_DAYS = 7


@dataclass(frozen=True)
class Row:
    """One statement row, read and ready. `side` is what it does to the statement's account."""

    ref: str
    account: Account
    draft: Draft
    side: Side
    data: dict
    key: str = ""

    @property
    def pending(self) -> bool:
        return self.data.get("status") == "pending"

    @property
    def choice(self) -> str:
        return self.data.get("if_duplicate", "ask")

    @property
    def other_account(self) -> int | None:
        others = [side.account for side in self.draft.sides if side.account != self.account.pk]
        return others[0] if self.draft.kind == Entry.Kind.TRANSFER else None

    def with_key(self, key: str) -> "Row":
        return replace(self, key=key, draft=self.draft.with_row_key(key, self.account.pk))

    def other_side_of(self, other: "Row") -> bool:
        """Two statements show the same move between two accounts, once each."""
        return (
            self.other_account == other.account.pk
            and other.other_account == self.account.pk
            and abs(self.draft.date - other.draft.date) <= timedelta(days=MOVE_DAYS)
            and any(
                (side.account, side.amount, side.row_key) == (self.account.pk, self.side.amount, "")
                for side in other.draft.sides
            )
        )


def with_keys(rows: Sequence[Row]) -> list[Row]:
    """The same row sent again gets the same key. Equal rows in one call are numbered.

    Any other wording gives another key. Such a row is asked about and never dropped.
    """
    seen: Counter = Counter()
    keyed = []
    for row in rows:
        text = " ".join((row.draft.bank_text or row.draft.merchant).lower().split())
        what = (row.account.pk, row.draft.date.isoformat(), row.side.amount, text, row.pending)
        seen[what] += 1
        keyed.append(row.with_key(hashlib.sha256(repr((*what, seen[what])).encode()).hexdigest()))
    return keyed


class Known:
    """What the book already holds around the days of these rows."""

    def __init__(self, book: Book, rows: Sequence[Row]):
        days = [row.draft.date for row in rows]
        accounts = {row.account.pk for row in rows} | {row.other_account for row in rows} - {None}
        nearby = Posting.objects.filter(
            entry__book=book,
            account__in=accounts,
            entry__date__range=(
                min(days) - timedelta(days=MOVE_DAYS),
                max(days) + timedelta(days=MOVE_DAYS),
            ),
        ).exclude(entry__kind__in=[Entry.Kind.OPENING, Entry.Kind.CORRECTION])
        self._by_amount: dict[tuple[int, int], list[Posting]] = defaultdict(list)
        self._accounts_of: dict[int, set[int]] = defaultdict(set)
        for posting in nearby.select_related("entry").order_by("id"):
            self._by_amount[posting.account_id, posting.amount].append(posting)
            self._accounts_of[posting.entry_id].add(posting.account_id)
        keys = [row.key for row in rows]
        recorded = Posting.objects.filter(entry__book=book, row_key__in=keys)
        # A skipped row counts again when the entry it repeated is deleted.
        skipped = book.held_rows.filter(row_key__in=keys, skipped=True).exclude(match__deleted=True)
        self.keys = {
            *recorded.values_list("row_key", flat=True),
            *skipped.values_list("row_key", flat=True),
        }
        self._used = set(recorded.values_list("pk", flat=True))

    def closest(
        self, rows: Iterable[Row], candidates: Callable[[Row], list[Posting]]
    ) -> dict[str, Posting]:
        """Pairs rows with entries, nearest dates first. An entry stands for one row only."""
        pairs = [
            (_days_apart(row, posting), number, posting.pk, row.key, posting)
            for number, row in enumerate(rows)
            for posting in candidates(row)
        ]
        found: dict[str, Posting] = {}
        for *_, key, posting in sorted(pairs, key=lambda pair: pair[:3]):
            if key not in found and posting.pk not in self._used:
                found[key] = posting
                self._used.add(posting.pk)
        return found

    def same_moves(self, row: Row) -> list[Posting]:
        """Moves recorded by hand or from the other account's statement."""
        return [
            posting
            for posting in self._by_amount[row.account.pk, row.side.amount]
            if row.other_account in self._accounts_of[posting.entry_id]
            and posting.entry.kind == Entry.Kind.TRANSFER
            and not posting.row_key
            and _days_apart(row, posting) <= MOVE_DAYS
        ]

    def similar(self, row: Row) -> list[Posting]:
        """The same amount on the same account around the same day."""
        return [
            posting
            for posting in self._by_amount[row.account.pk, row.side.amount]
            if _days_apart(row, posting)
            <= (MOVE_DAYS if posting.entry.kind == Entry.Kind.TRANSFER else SAME_DAYS)
        ]

    def logged_as_spending(self, row: Row) -> list[Posting]:
        """The other side of this move, already recorded as an expense, income or refund."""
        if row.other_account is None:
            return []
        other = next(side for side in row.draft.sides if side.account == row.other_account)
        return [
            posting
            for posting in self._by_amount[row.other_account, other.amount]
            if posting.entry.kind != Entry.Kind.TRANSFER and _days_apart(row, posting) <= MOVE_DAYS
        ]


def _days_apart(row: Row, posting: Posting) -> int:
    return abs((posting.entry.date - row.draft.date).days)


def now_final(waiting: Iterable[HeldRow], final: Iterable[Row]) -> set[HeldRow]:
    """The pending rows whose final row is here. One final row stands for one pending row.

    The same shop goes first. The bank can change the text, so the amount alone is enough too,
    but only when no row that stays could be the one: if it is not clear, all of them stay.
    """
    waiting = sorted(waiting, key=lambda item: (day_of(item), item.pk))
    final = sorted(final, key=lambda row: row.draft.date)
    same_shop = _pairs(waiting, final, _same_shop)
    others = _pairs(waiting, final, _fits)
    while waiting:
        stays = waiting.pop()
        unclear = [item for item, row in others.items() if _fits(stays, row)]
        for item in unclear:
            del others[item]
        waiting += unclear
    return same_shop.keys() | others.keys()


def _pairs(
    waiting: list[HeldRow], final: list[Row], fits: Callable[[HeldRow, Row], bool]
) -> dict[HeldRow, Row]:
    """Each final row takes one off the list: of the same text, or the same day, or the oldest."""
    found = {}
    for row in list(final):
        fitting = [item for item in waiting if fits(item, row)]
        if fitting:
            item = min(
                fitting,
                key=lambda item: (
                    item.row["description"] != row.data["description"],
                    day_of(item) != row.data["date"],
                ),
            )
            found[item] = row
            waiting.remove(item)
            final.remove(row)
    return found


def day_of(item: HeldRow) -> str:
    return item.row.get("date") or item.at.date().isoformat()


def _fits(item: HeldRow, row: Row) -> bool:
    """The same money, in the same direction, around the same day."""
    payers = {(one.get("split") or {}).get("paid_by") for one in (item.row, row.data)} - {None}
    return (
        item.account_id == row.account.pk
        and item.row["amount"] == row.data["amount"]
        and _comes_in(item.row) == _comes_in(row.data)
        and abs((row.draft.date - date.fromisoformat(day_of(item))).days) <= MOVE_DAYS
        and len(payers) < 2
    )


def _comes_in(row: dict) -> bool:
    return row.get("kind") in ("income", "refund") or row.get("from_account") is not None


def _same_shop(item: HeldRow, row: Row) -> bool:
    """By the clean names. Has one of them only the text of the bank? Then by that too."""
    if not _fits(item, row):
        return False
    both = item.row.get("merchant") and row.data.get("merchant")
    fields = ("merchant",) if both else ("merchant", "description")
    one, other = (
        {merchant_key(data.get(name) or "") for name in fields} - {""}
        for data in (item.row, row.data)
    )
    return bool(one & other)
