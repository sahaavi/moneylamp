"""Finds out whether a statement row is already recorded."""

import hashlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from moneylamp.book.drafts import Draft, Side, plain
from moneylamp.book.models import Account, Book, Entry, HeldRow, Posting

SAME_DAYS = 3
MOVE_DAYS = 7
# What says that a pending and a final row are of one shop, the surest last.
NOTHING, SAME_WORDS, SAME_TEXT, NAME = range(4)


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


def now_final(waiting: Iterable[HeldRow], final: Iterable[Row]) -> dict[HeldRow, str]:
    """The pending rows whose final row is here, with its key. One stands for one pending row.

    The surest pairs count first (this is a "rank-maximal matching"). A pending row stays when one
    of another shop or person could take its place, because then it is not clear which is final.
    """
    waiting = sorted(waiting, key=lambda item: (day_of(item), item.row_key))
    likeness: dict[tuple[int, bool], dict[str, list[HeldRow]]] = defaultdict(dict)
    for row in sorted(final, key=lambda row: (row.draft.date, row.key)):
        fitting = [item for item in waiting if _fits(item, row)]
        for item in sorted(fitting, key=lambda item, data=row.data: _differences(item, data)):
            likeness[_likeness(item.row, row.data)].setdefault(row.key, []).append(item)
    pairs: dict[HeldRow, str] = {}
    choices: dict[str, list[HeldRow]] = {}
    settled: set[HeldRow | str] = set()
    for _, more in sorted(likeness.items(), reverse=True):
        for key, items in more.items():
            if key not in settled:
                choices.setdefault(key, []).extend(i for i in items if i not in settled)
        pairs = _pairs(choices, pairs)
        loose, beside = _loose(pairs, choices)
        settled |= (pairs.keys() | set(pairs.values())) - loose
        choices = {
            key: [i for i in items if {i, key} & loose or not {i, key} & beside]
            for key, items in choices.items()
        }
    unclear = _unclear(pairs, choices, settled)
    return {item: key for item, key in pairs.items() if item not in unclear}


def _pairs(choices: dict[str, list[HeldRow]], before: dict[HeldRow, str]) -> dict[HeldRow, str]:
    """As many pairs as possible. A final row moves to another choice when that makes room."""
    taken = dict(before)

    def take(key: str, asked: set[HeldRow]) -> bool:
        for item in choices[key]:
            if item not in taken:
                taken[item] = key
                return True
        for item in choices[key]:
            if item not in asked:
                asked.add(item)
                if take(taken[item], asked):
                    taken[item] = key
                    return True
        return False

    asked: set[HeldRow] = set()
    paired = set(before.values())
    for key in choices:
        if key not in paired and take(key, asked):  # until then, who could not move still cannot
            asked = set()
    return taken


def _loose(pairs: dict[HeldRow, str], choices: dict[str, list[HeldRow]]) -> tuple[set, set]:
    """The rows that as many pairs could also leave out, and the rows these could pair with."""
    near = defaultdict(list)
    for key, items in choices.items():
        for item in items:
            near[key].append(item)
            near[item].append(key)
    partner = pairs | {key: item for item, key in pairs.items()}
    todo = [one for one in near if one not in partner]
    loose, beside = set(todo), set()
    while todo:
        for other in near[todo.pop()]:
            beside.add(other)
            if partner[other] not in loose:
                loose.add(partner[other])
                todo.append(partner[other])
    return loose, beside


def _unclear(
    pairs: dict[HeldRow, str], choices: dict[str, list[HeldRow]], settled: set
) -> set[HeldRow]:
    """Paired rows that would stay if one of another kind, which has no pair, were the final one.

    A settled row always has a pair. It can only move on, and take the place of the next row.
    """
    pending = {key: item for item, key in pairs.items()}
    options = defaultdict(list)
    for key, items in choices.items():
        for item in items:
            options[item].append(key)
    kinds = {item: _kind(item.row) for item in options}
    todo = [(item, kinds[item]) for item in options if item not in pairs]
    seen, unclear = defaultdict(set), set()
    while todo:
        item, kind = todo.pop()
        for key in options[item]:
            other = pending[key]
            if other not in settled and kinds[other] != kind:
                unclear.add(other)
            comes = kind if other in settled else kinds[other]
            # Two kinds are enough: one of them differs from any row that comes next.
            if comes not in seen[other] and len(seen[other]) < 2:
                seen[other].add(comes)
                todo.append((other, comes))
    return unclear


def day_of(item: HeldRow) -> str:
    return item.row.get("date") or item.at.date().isoformat()


def _fits(item: HeldRow, row: Row) -> bool:
    """The same money, in the same direction, around the same day, and nothing says otherwise."""
    details = zip(
        (*_move(item.row), *_split(item.row)), (*_move(row.data), *_split(row.data)), strict=True
    )
    return (
        item.account_id == row.account.pk
        and item.row["amount"] == row.data["amount"]
        and _comes_in(item.row) == _comes_in(row.data)
        and abs((row.draft.date - date.fromisoformat(day_of(item))).days) <= MOVE_DAYS
        and all(one == other or None in (one, other) for one, other in details)
    )


def _comes_in(row: dict) -> bool:
    return row.get("kind") in ("income", "refund") or row.get("from_account") is not None


def _move(row: dict) -> tuple:
    """The other account or group, and the person who paid back. None where the row is silent."""
    return row.get("from_account"), row.get("to_account"), row.get("person")


def _split(row: dict) -> tuple:
    split = row.get("split") or {}
    return split.get("group"), split.get("paid_by")


def _name(row: dict) -> str:
    """A number in a name belongs to it: Cafe 21 is not Cafe 99."""
    return plain(row.get("merchant") or "")


def _words(text: str) -> tuple[list[str], Counter]:
    """The words of a text, and apart from them its numbers. LEMON123 is a word.

    The bank adds a number to the same shop, of the store or the payment, and changes it.
    """
    words = text.split()
    numbers = [word for word in words if word.isdecimal()]
    if len(numbers) == len(words):
        return words, Counter()
    return [word for word in words if not word.isdecimal()], Counter(numbers)


def _kind(row: dict) -> tuple:
    """Two waiting rows of one kind are as good as each other: it does not matter which one goes."""
    shop = _name(row) or plain(row["description"])
    return _move(row) if any(_move(row)) else shop, *_split(row)


def _likeness(pending: dict, final: dict) -> tuple[int, int, bool]:
    """How much says that two rows of the same money are the same purchase or move."""
    same_split = any(_split(pending)) and _split(pending) == _split(final)
    return *_same_shop(pending, final), same_split


def _same_shop(pending: dict, final: dict) -> tuple[int, int]:
    if any(_move(pending)) and _move(pending) == _move(final):
        return NAME, 0
    name, final_name = _name(pending), _name(final)
    text, final_text = plain(pending["description"]), plain(final["description"])
    if (name or final_name) and (name or text) == (final_name or final_text):
        return NAME, 0
    if name and final_name:
        return NOTHING, 0
    if final_name:
        # A text that is only alike can be of who took the payment, such as "PAYPAL".
        same = text == final_text or _name_in(text, final_name) != (NOTHING, 0)
        return (SAME_TEXT if same else NOTHING), 0
    return max(_same_text(text, final_text), _name_in(final_text, name))


def _same_text(one: str, other: str) -> tuple[int, int]:
    """How alike two texts are, and how many numbers they share."""
    if one and one == other:
        return SAME_TEXT, 0
    (words, numbers), (others, other_numbers) = _words(one), _words(other)
    if not words or words != others:
        return NOTHING, 0
    return SAME_WORDS, (numbers & other_numbers).total()


def _name_in(text: str, name: str) -> tuple[int, int]:
    """Whether the text is the full name, with its own numbers, and at most other numbers."""
    return _same_text(name, text) if _words(name)[1] <= _words(text)[1] else (NOTHING, 0)


def _differences(item: HeldRow, data: dict) -> tuple[bool, bool]:
    """Of two rows of one kind, the one with the same text goes first, then of the same day."""
    same_text = plain(item.row["description"]) == plain(data["description"])
    return not same_text, day_of(item) != data["date"]
