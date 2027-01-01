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
    """The pending rows whose final row is here: first by the same shop, then by any text.

    Do more pending rows than final rows fit? Then it is not clear which one it is, and all stay.
    """
    waiting, final, found = list(waiting), list(final), set()
    for same_shop in (True, False):
        for item in list(waiting):
            own = [row for row in final if _fits(item, row, same_shop)]
            rivals = [one for one in waiting if any(_fits(one, row, same_shop) for row in own)]
            if own and len(rivals) <= len(own):
                final.remove(min(own, key=lambda row: _days_waited(item, row)))
                waiting.remove(item)
                found.add(item)
    return found


def day_of(item: HeldRow) -> str:
    return item.row.get("date") or item.at.date().isoformat()


def _fits(item: HeldRow, row: Row, same_shop: bool) -> bool:
    return (
        item.account_id == row.account.pk
        and item.row["amount"] == row.data["amount"]
        and _comes_in(item.row) == _comes_in(row.data)
        and _days_waited(item, row) <= MOVE_DAYS
        and (not same_shop or bool(_shop_names(item.row) & _shop_names(row.data)))
    )


def _comes_in(row: dict) -> bool:
    return row.get("kind") in ("income", "refund") or row.get("from_account") is not None


def _days_waited(item: HeldRow, row: Row) -> int:
    return abs((row.draft.date - date.fromisoformat(day_of(item))).days)


def _shop_names(row: dict) -> set[str]:
    """The bank's text and the clean name, because a row may have only one of them."""
    return {merchant_key(row.get(name) or "") for name in ("description", "merchant")} - {""}
