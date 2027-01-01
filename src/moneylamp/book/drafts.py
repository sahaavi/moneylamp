"""Builds an entry from what a person or agent typed. Nothing is saved here."""

import re
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from typing import Self

from pydantic import Field

from moneylamp.book.inputs import MOST_LINES, Input
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.models import Account, Entry
from moneylamp.book.money import allocate, check_currency, show, to_minor
from moneylamp.book.setup import today
from moneylamp.book.splits import Part, Split, SplitInput, read_settlement, read_split
from moneylamp.problems import Problem

KINDS = ("expense", "income", "refund", "transfer")
MAX_DAYS_AHEAD = 366


class LineInput(Input):
    category: Reference
    amount: str


class OriginalInput(Input):
    amount: str
    currency: str


class EntryInput(Input):
    kind: str = "expense"
    amount: str
    account: Reference | None = None
    date: str | None = None
    merchant: str = ""
    category: Reference | None = None
    lines: list[LineInput] | None = Field(None, max_length=MOST_LINES)
    note: str = ""
    to_account: Reference | None = None
    to_amount: str | None = None
    home_amount: str | None = None
    original: OriginalInput | None = None
    event: Reference | None = None
    split: SplitInput | None = None
    person: Reference | None = None


@dataclass(frozen=True)
class Side:
    amount: int
    currency: str
    home_amount: int
    account: int | None = None
    category: int | None = None
    sets_rate: bool = False
    row_key: str = ""


@dataclass(frozen=True)
class Draft:
    date: date
    kind: str
    sides: tuple[Side, ...]
    merchant: str = ""
    merchant_key: str = ""
    bank_text: str = ""
    note: str = ""
    original_amount: int | None = None
    original_currency: str = ""
    event_id: int | None = None
    group_id: int | None = None
    paid_by_id: int | None = None
    copy_of_id: int | None = None
    stated: int | None = None
    shares: tuple[Part, ...] = ()

    @property
    def total(self) -> int:
        """All that was paid for a shared entry, in the currency of the group."""
        return sum(part.amount for part in self.shares)

    def as_json(self) -> dict:
        return asdict(self) | {"date": self.date.isoformat()}

    @classmethod
    def from_json(cls, data: dict) -> Self:
        sides = tuple(Side(**side) for side in data["sides"])
        shares = tuple(Part(**part) for part in data["shares"])
        read = {"date": date.fromisoformat(data["date"]), "sides": sides, "shares": shares}
        return cls(**data | read)

    def with_row_key(self, key: str, account: int) -> Self:
        """Mark the side that came from a statement row. The key survives a change of account."""
        accounts = [side.account for side in self.sides]
        free = [index for index, side in enumerate(self.sides) if not side.row_key]
        marked = accounts.index(account) if account in accounts else next(iter(free), None)
        return replace(
            self,
            sides=tuple(
                replace(side, row_key=key) if index == marked else side
                for index, side in enumerate(self.sides)
            ),
        )

    def with_row_keys_of(self, other: Self | None) -> Self:
        draft = self
        for side in other.sides if other else ():
            if side.row_key:
                draft = draft.with_row_key(side.row_key, side.account)
        return draft

    def without_row_keys(self, keys: set[str]) -> Self:
        gone = (replace(side, row_key="") if side.row_key in keys else side for side in self.sides)
        return replace(self, sides=tuple(gone))

    def as_given(self) -> Self:
        """Without what the app adds: row keys, and the amount that makes a stated balance true."""
        if self.stated is not None:
            return replace(self, sides=())
        return replace(self, sides=tuple(replace(side, row_key="") for side in self.sides))


def plain(text: str) -> str:
    """Only the words and numbers, in small letters."""
    return " ".join(re.sub(r"[^\w\s]|_", " ", text.lower()).split())


def merchant_key(text: str) -> str:
    """'GREENLEAF MARKET #118' and 'Greenleaf Market 204' are the same shop."""
    words = plain(text).split()
    kept = [word for word in words if not re.search(r"\d", word)]
    return " ".join(kept or words)[:120]


def read_date(
    text: str | None, lookup: Lookup, field: str = "date", *, ahead: int = MAX_DAYS_AHEAD
) -> date:
    now = today(lookup.book)
    if not text:
        return now
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise Problem(
            f"{text!r} is not a date. Use YYYY-MM-DD, for example 2026-12-09.", field=field
        ) from None
    if not ahead and day > now:
        message = f"{text} is still to come. Today is {now} here. Leave the date out for today."
        raise Problem(message, field=field)
    if day > now + timedelta(days=ahead) or day.year < 1970:
        raise Problem(f"{text} is too far in the past or future.", field=field)
    return day


def read_amount(text: str, currency: str, field: str = "amount") -> int:
    amount = to_minor(text, currency, field=field)
    if amount <= 0:
        raise Problem(
            "The amount must be more than zero. The kind says which way it goes.", field=field
        )
    return amount


def _home_amount(
    data: EntryInput, account: Account, amount: int, day: date, lookup: Lookup
) -> tuple[int, bool]:
    """What it was worth at home, and whether that was given."""
    home = lookup.book.home_currency
    if data.home_amount is None or account.currency == home:
        return lookup.to_home(amount, account.currency, day), False
    home_amount = read_amount(data.home_amount, home, "home_amount")
    lookup.learn_rate(amount, account.currency, home_amount, day)
    return home_amount, True


def _category_sides(
    data: EntryInput, account: Account, amount: int, home: int, lookup: Lookup, key: str
):
    """The other side of the account: one or more categories that share the same total."""
    kind = "income" if data.kind == "income" else "expense"
    if not data.lines:
        if data.category:
            category = lookup.category(data.category, kind).pk
        else:
            told_none = "category" in data.model_fields_set
            category = None if told_none else lookup.guess_category(key, kind)
        return (Side(amount, account.currency, home, category=category),)
    amounts = [read_amount(line.amount, account.currency, "lines") for line in data.lines]
    if sum(amounts) != abs(amount):
        total, wanted = show(sum(amounts), account.currency), show(abs(amount), account.currency)
        raise Problem(f"The lines add up to {total}, but the entry is {wanted}.", field="lines")
    sign = 1 if amount > 0 else -1
    return tuple(
        Side(
            sign * part,
            account.currency,
            home_part,
            category=lookup.category(line.category, kind, "lines").pk,
        )
        for line, part, home_part in zip(data.lines, amounts, allocate(home, amounts), strict=True)
    )


def _transfer_sides(data: EntryInput, account: Account, amount: int, day: date, lookup: Lookup):
    if data.to_account is None:
        raise Problem("Which other account of yours did it go to?", field="to_account")
    if data.category or data.lines:
        raise Problem("Moving your own money has no category.", field="category")
    other = lookup.account(data.to_account, "to_account")
    if other == account:
        raise Problem("Choose two different accounts.", field="to_account")
    arrived = amount
    if other.currency != account.currency:
        if data.to_amount is None:
            message = f"How much arrived on {other.name}, in {other.currency}?"
            raise Problem(message, field="to_amount")
        arrived = read_amount(data.to_amount, other.currency, "to_amount")
    elif data.to_amount and read_amount(data.to_amount, other.currency, "to_amount") != amount:
        raise Problem(
            "Both sides must be equal. Record a fee as its own expense.", field="to_amount"
        )
    if other.currency == lookup.book.home_currency:
        home, given = arrived, account.currency != other.currency
        lookup.learn_rate(amount, account.currency, home, day)
    else:
        home, given = _home_amount(data, account, amount, day, lookup)
        lookup.learn_rate(arrived, other.currency, home, day)
    return (
        Side(-amount, account.currency, -home, account=account.pk, sets_rate=given),
        Side(
            arrived,
            other.currency,
            home,
            account=other.pk,
            sets_rate=other.currency not in {account.currency, lookup.book.home_currency},
        ),
    )


def _own_sides(data: EntryInput, day: date, lookup: Lookup, key: str) -> tuple[Side, ...]:
    """Money on one of the person's accounts, and the category it belongs to."""
    if data.account is None:
        raise Problem("From which account?", field="account")
    account = lookup.account(data.account)
    if account.kind == Account.Kind.GROUP:
        raise Problem(f"{account.name} is a group. Say with 'split' who paid.", field="account")
    amount = read_amount(data.amount, account.currency)
    home, given = _home_amount(data, account, amount, day, lookup)
    sign = -1 if data.kind == "expense" else 1
    return (
        Side(sign * amount, account.currency, sign * home, account=account.pk, sets_rate=given),
        *_category_sides(data, account, -sign * amount, -sign * home, lookup, key),
    )


def _sides_paid_by_other(
    data: EntryInput, split: Split, day: date, lookup: Lookup, key: str
) -> tuple[tuple[Side, ...], tuple[Part, ...]]:
    """Someone else paid: no money moved here, but the person's own part is spending."""
    if data.account is not None:
        message = f"{split.payer.name} paid, so leave out your account."
        raise Problem(message, field="account")
    if data.home_amount is not None:
        raise Problem("Give home_amount only for what you paid.", field="home_amount")
    amount = read_amount(data.amount, split.group.currency)
    parts = split.parts(amount if data.kind == "expense" else -amount)
    mine = next(part.amount for part in parts if part.member == split.me)
    home = lookup.to_home(mine, split.group.currency, day)
    category = _category_sides(data, split.account, mine, home, lookup, key)
    return (Side(-mine, split.group.currency, -home, account=split.account.pk), *category), parts


def _share(
    sides: tuple[Side, ...], split: Split, lookup: Lookup
) -> tuple[tuple[Side, ...], tuple[Part, ...]]:
    """The person paid all of it. Only their own part is spending, the group owes the rest."""
    money, category = sides
    currency = split.group.currency
    if money.currency == currency:
        total = -money.amount
    elif lookup.book.home_currency == currency:
        total = -money.home_amount
    else:
        message = f"{split.group.name} is in {currency}. Pay from an account in {currency}."
        raise Problem(message, field="split")
    parts = split.parts(total)
    mine = next((part.amount for part in parts if part.member == split.me), 0)
    weights = [abs(mine), abs(total - mine)]
    own, _ = allocate(category.amount, weights)
    own_home, rest_home = allocate(category.home_amount, weights)
    rest = Side(total - mine, currency, rest_home, account=split.account.pk)
    return (money, replace(category, amount=own, home_amount=own_home), rest), parts


def _shared_sides(data: EntryInput, day: date, lookup: Lookup, key: str):
    if data.kind not in {"expense", "refund"}:
        raise Problem("Only spending and refunds can be split.", field="split")
    if data.lines:
        message = "Split it over categories or over people, not both. Record two entries."
        raise Problem(message, field="split")
    split = read_split(data.split, data.amount, lookup)
    if split.payer.pk != split.me:
        sides, parts = _sides_paid_by_other(data, split, day, lookup, key)
    else:
        sides, parts = _share(_own_sides(data, day, lookup, key), split, lookup)
    return sides, {"group_id": split.group.pk, "paid_by_id": split.payer.pk, "shares": parts}


def _moved_sides(data: EntryInput, day: date, lookup: Lookup):
    if data.split:
        raise Problem("A move is not split. Give 'person' to settle up.", field="split")
    if data.account is None:
        raise Problem("From which account?", field="account")
    account = lookup.account(data.account)
    sides = _transfer_sides(data, account, read_amount(data.amount, account.currency), day, lookup)
    receiver = lookup.account(data.to_account, "to_account")
    amount = abs(sides[0 if account.kind == Account.Kind.GROUP else 1].amount)
    settled = read_settlement(account, receiver, amount, data.person, lookup)
    if settled is None:
        return sides, {}
    group, payer, parts = settled
    return sides, {"group_id": group.pk, "paid_by_id": payer, "shares": parts}


def build(data: EntryInput, lookup: Lookup, *, bank_text: str = "") -> Draft:
    if data.kind not in KINDS:
        raise Problem(f"The kind must be one of {', '.join(KINDS)}.", field="kind")
    day = read_date(data.date, lookup)
    key = merchant_key(data.merchant or bank_text)
    shared = {}
    if data.kind == "transfer":
        sides, shared = _moved_sides(data, day, lookup)
    elif data.to_account is not None or data.to_amount is not None:
        raise Problem("Only a transfer goes to another account.", field="to_account")
    elif data.person is not None:
        raise Problem("Only settling up is with a person.", field="person")
    elif data.split:
        sides, shared = _shared_sides(data, day, lookup, key)
    else:
        sides = _own_sides(data, day, lookup, key)
    original = data.original
    currency = check_currency(original.currency, field="original") if original else ""
    return Draft(
        date=day,
        kind=data.kind,
        sides=sides,
        merchant=data.merchant[:120],
        merchant_key=key,
        bank_text=bank_text[:300],
        note=data.note,
        original_amount=read_amount(original.amount, currency, "original") if original else None,
        original_currency=currency,
        event_id=None if data.event is None else lookup.find_event(data.event).pk,
        **shared,
    )


def balance_draft(account: Account, amount: int, day: date, kind: Entry.Kind, lookup: Lookup):
    """A starting balance or a correction. It is neither spending nor income."""
    if amount and lookup.rate(account.currency, day) is None:
        message = f"What is 1 {account.currency} worth in {lookup.book.home_currency}? Give 'rate'."
        raise Problem(message, field="rate")
    home = lookup.to_home(amount, account.currency, day)
    return Draft(
        date=day,
        kind=kind,
        sides=(
            Side(amount, account.currency, home, account=account.pk),
            Side(-amount, account.currency, -home),
        ),
    )
