"""Recording, changing and finding entries."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from typing import Any

from django.db import transaction
from django.db.models import Exists, OuterRef, Q, QuerySet, Sum
from pydantic import Field

from moneylamp.book import ledger
from moneylamp.book.categories import remember
from moneylamp.book.drafts import (
    Draft,
    EntryInput,
    LineInput,
    OriginalInput,
    Side,
    build,
    merchant_key,
    read_date,
)
from moneylamp.book.inputs import MOST_LINES, Input
from moneylamp.book.ledger import Change
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.models import Action, Book, Entry, Member, Posting, Share
from moneylamp.book.money import show, to_minor
from moneylamp.book.questions import check_not_asked
from moneylamp.book.splits import ME, SplitInput, someone_else_paid
from moneylamp.problems import Problem

SPENDING = (Entry.Kind.EXPENSE, Entry.Kind.REFUND)
EDITABLE = (*SPENDING, Entry.Kind.INCOME, Entry.Kind.TRANSFER)


class NewEntry(EntryInput):
    request_id: str = Field("", max_length=64)


class EntryChange(Input):
    """Only the fields that are sent change."""

    kind: str | None = None
    amount: str | None = None
    account: Reference | None = None
    date: str | None = None
    merchant: str | None = None
    category: Reference | None = None
    lines: list[LineInput] | None = Field(None, max_length=MOST_LINES)
    note: str | None = None
    to_account: Reference | None = None
    to_amount: str | None = None
    home_amount: str | None = None
    original: OriginalInput | None = None
    event: Reference | None = None
    split: SplitInput | None = None
    person: Reference | None = None


class Filters(Input):
    text: str = ""
    shop: str | None = None  # exactly this name, "none" for entries without one
    account: Reference | None = None
    category: Reference | None = None
    event: Reference | None = None
    kind: str | None = None
    since: str | None = None
    until: str | None = None
    minimum: str | None = None
    maximum: str | None = None
    after: str = ""
    limit: int = Field(50, ge=1, le=200)


@transaction.atomic
def record(book: Book, data: NewEntry, *, by: str) -> Action:
    ledger.lock(book)
    request = ledger.request_for(data.request_id, data.model_dump(exclude={"request_id"}))
    if done := ledger.earlier(book, request):
        return done
    lookup = Lookup(book)
    draft = build(data, lookup)
    check_not_asked(book, draft)
    changes = [Change(None, draft)]
    return ledger.commit(book, changes, kind=Action.Kind.ADD, by=by, request=request)


def get_entry(book: Book, entry_id: int, *, deleted: bool = False) -> Entry:
    entry = book.entries.filter(pk=entry_id).first()
    if entry is None or (entry.deleted and not deleted):
        raise Problem("This entry does not exist.", code="not_found", status=404)
    return entry


def _as_input(draft: Draft, book: Book) -> dict[str, Any]:
    """An entry in the shape it was typed, so an edit is 'the same again, but …'."""
    first, *others = draft.sides

    def typed(side: Side) -> str:
        return show(abs(side.amount), side.currency)

    data = {
        "kind": draft.kind,
        "date": draft.date.isoformat(),
        "amount": typed(first),
        "account": first.account,
        "merchant": draft.merchant,
        "note": draft.note,
        "event": draft.event_id,
        "home_amount": show(abs(first.home_amount), book.home_currency),
    }
    if draft.original_currency:
        amount = show(draft.original_amount, draft.original_currency)
        data["original"] = {"amount": amount, "currency": draft.original_currency}
    if draft.shares:
        data |= _split_as_input(draft, book)
    if draft.kind == Entry.Kind.TRANSFER:
        return data | {"to_account": others[0].account, "to_amount": typed(others[0])}
    spent = [side for side in others if side.account is None]
    if len(spent) > 1:
        lines = [{"category": side.category, "amount": typed(side)} for side in spent]
        return data | {"lines": lines}
    return data | {"category": spent[0].category}


def _split_as_input(draft: Draft, book: Book) -> dict[str, Any]:
    me = Member.objects.select_related("group").get(account__book=book, group=draft.group_id)
    if draft.kind == Entry.Kind.TRANSFER:
        both = {draft.paid_by_id, draft.shares[0].member}
        return {"person": next(iter(both - {me.pk}))}
    parts = {str(part.member): str(part.weight) for part in draft.shares}
    split = {"group": me.account_id, "paid_by": draft.paid_by_id, "parts": parts}
    if draft.paid_by_id == me.pk:
        return {"split": split}
    total = show(abs(draft.total), me.group.currency)
    return {"split": split, "amount": total, "account": None, "home_amount": None}


def _merged(old: dict[str, Any], new: dict[str, Any], lookup: Lookup) -> dict[str, Any]:
    """Another payer keeps the parts, and other parts keep the payer."""
    given = {name: value for name, value in new.items() if value is not None}
    if "group" in given and lookup.account(given["group"], "split").pk != old["group"]:
        raise Problem("Delete this and add it to the other group.", field="split")
    parts = given.keys() & {"parts", "percent", "amounts"}
    return {name: old[name] for name in old if name != "parts" or not parts} | given


def _outdated(base: dict, changes: dict, before: Draft, lookup: Lookup) -> set[str]:
    """What the entry cannot keep, because something it depends on really changed."""
    first, drop = before.sides[0], set()
    moved = any(
        changes.get(name) is not None and lookup.account(changes[name], name).pk != base.get(name)
        for name in ("account", "to_account")
    )
    amount = changes.get("amount")
    if moved or (amount and to_minor(amount, first.currency) != abs(first.amount)):
        drop |= {"to_amount", "home_amount"}
    if changes.get("date", base["date"]) != base["date"] and not first.sets_rate:
        drop.add("home_amount")
    if changes.get("category") or changes.get("lines"):
        drop |= {"category", "lines"}
    kind = changes.get("kind", before.kind)
    if kind != before.kind and not {kind, before.kind} <= set(SPENDING):
        drop |= {"category", "lines", "to_account", "to_amount", "split", "person"}
    split = changes.get("split")
    if split and someone_else_paid(SplitInput.model_validate(split), lookup):
        drop |= {"account", "home_amount"}
    if "person" in base:
        # Another own account changes nothing between the two people. Another group does.
        names = ("account", "to_account")
        old = {base[name] for name in names}
        ends = [changes.get(name) or base[name] for name in names]
        group = next(a.pk for a in lookup.accounts if a.pk in old and a.kind == a.Kind.GROUP)
        if group not in {lookup.account(end).pk for end in ends}:
            drop.add("person")
    return drop


@transaction.atomic
def change_many(book: Book, steps: Sequence[tuple[int, EntryChange]], *, by: str) -> Action:
    """All changes together are one step to undo."""
    ledger.lock(book)
    if len({entry_id for entry_id, _ in steps}) != len(steps):
        raise Problem("Give each entry once.", field="id")
    changes = [_changed(book, get_entry(book, entry_id), data) for entry_id, data in steps]
    return ledger.commit(book, changes, kind=Action.Kind.EDIT, by=by)


def change(book: Book, entry_id: int, data: EntryChange, *, by: str) -> Action:
    return change_many(book, [(entry_id, data)], by=by)


def _changed(book: Book, entry: Entry, data: EntryChange) -> Change:
    if entry.kind not in EDITABLE:
        raise Problem("Change this with 'Set balance' on the account.", field="kind")
    before = ledger.drafts_of([entry])[entry.pk]
    lookup = Lookup(
        book,
        keep_accounts={side.account for side in before.sides},
        keep_categories={side.category for side in before.sides},
        keep_members={part.member for part in before.shares} | {before.paid_by_id},
    )
    changes = data.model_dump(exclude_unset=True)
    if before.copy_of_id:
        draft = _changed_copy(before, changes, lookup)
    else:
        base = _as_input(before, book)
        if "split" in base and changes.get("split") is not None:
            changes["split"] = _merged(base["split"], changes["split"], lookup)
        drop = _outdated(base, changes, before, lookup) - set(changes)
        kept = {name: value for name, value in base.items() if name not in drop}
        draft = build(EntryInput.model_validate(kept | changes), lookup, bank_text=entry.bank_text)
        first = draft.sides[0]
        home_was_kept = kept.get("home_amount") is not None and "home_amount" not in changes
        given = before.sides[0].sets_rate or (first.sets_rate and not home_was_kept)
        sides = (replace(first, sets_rate=given), *draft.sides[1:])
        draft = replace(draft, sides=sides).with_row_keys_of(before)
        if not before.group_id:
            check_not_asked(book, draft)
    chosen = draft.sides[1].category
    if changes.get("category") and draft.merchant_key and chosen != before.sides[1].category:
        remember(book, draft.merchant_key, chosen)
    return Change(entry, draft)


def _changed_copy(copy: Draft, changes: dict[str, Any], lookup: Lookup) -> Draft:
    """Someone else in the group recorded this. The person decides where it belongs for them."""
    if fixed := set(changes) - {"category", "note", "event", "merchant", "date", "account"}:
        message = "Someone else in the group recorded this, so only they can change that."
        raise Problem(message, field=fixed.pop(), code="recorded_by_other", status=409)
    sides = copy.sides
    if "category" in changes:
        wanted = changes["category"]
        category = None if wanted is None else lookup.category(wanted, "expense").pk
        sides = tuple(replace(s, category=category) if s.account is None else s for s in sides)
    if changes.get("account") is not None:
        to = lookup.account(changes["account"])
        old = {account.pk: account for account in lookup.accounts}
        own = {s.account for s in sides if s.account and old[s.account].kind != to.Kind.GROUP}
        if to.kind == to.Kind.GROUP or to.currency not in {old[pk].currency for pk in own}:
            raise Problem("Choose one of your own accounts in the same currency.", field="account")
        sides = tuple(replace(s, account=to.pk) if s.account in own else s for s in sides)
    event = changes.get("event")
    known = {name: changes[name] for name in ("note", "merchant") if changes.get(name) is not None}
    return replace(
        copy,
        sides=sides,
        date=read_date(changes["date"], lookup) if changes.get("date") else copy.date,
        event_id=(event and lookup.find_event(event).pk) if "event" in changes else copy.event_id,
        **known,
    )


@transaction.atomic
def remove(book: Book, entry_ids: Sequence[int], *, by: str) -> Action:
    ledger.lock(book)
    steps = [Change(get_entry(book, entry_id), None) for entry_id in dict.fromkeys(entry_ids)]
    return ledger.commit(book, steps, kind=Action.Kind.DELETE, by=by)


def describe(book: Book, entries: Sequence[Entry]) -> list[dict[str, Any]]:
    """Entries the way people read them: positive amounts, names instead of ids."""
    postings = defaultdict(list)
    rows = Posting.objects.filter(entry__in=entries).select_related("account", "category")
    for posting in rows.order_by("id"):
        postings[posting.entry_id].append(posting)
    events = dict(book.events.values_list("pk", "name"))
    splits = _splits(book, entries)
    return [
        _describe(book, entry, postings[entry.pk])
        | ({"event": events[entry.event_id]} if entry.event_id else {})
        | ({"split": splits[entry.pk]} if entry.pk in splits else {})
        for entry in entries
    ]


def _splits(book: Book, entries: Sequence[Entry]) -> dict[int, dict[str, Any]]:
    """Who paid and who owes what, for entries that are shared. Only what the group may see."""
    source = {entry.pk: entry.copy_of_id or entry.pk for entry in entries}
    origins = Entry.objects.filter(pk__in=source.values(), group__isnull=False, deleted=False)
    about = {origin.pk: origin for origin in origins.select_related("group", "book", "paid_by")}
    if not about:
        return {}
    mine = {
        m.group_id: m for m in Member.objects.filter(account__book=book).select_related("account")
    }
    shares = defaultdict(list)
    for share in Share.objects.filter(entry__in=about).select_related("member").order_by("member"):
        shares[share.entry_id].append(share)

    def shown(origin: Entry) -> dict[str, Any]:
        me, currency = mine[origin.group_id], origin.group.currency
        rows = shares[origin.pk]
        return {
            "group": me.account.name,
            "group_id": me.account_id,
            "paid_by": ME if origin.paid_by == me else origin.paid_by.name,
            "total": show(abs(sum(row.amount for row in rows)), currency),
            "currency": currency,
            "shares": [
                {
                    "name": ME if row.member == me else row.member.name,
                    "amount": show(abs(row.amount), currency),
                    "weight": row.weight,
                }
                for row in rows
            ],
            "added_by": ME if origin.book_id == book.pk else origin.book.name,
        }

    return {pk: shown(about[origin]) for pk, origin in source.items() if origin in about}


def _describe(book: Book, entry: Entry, postings: list[Posting]) -> dict[str, Any]:
    first = postings[0]
    signed = entry.kind in {Entry.Kind.OPENING, Entry.Kind.CORRECTION}

    def amount(value: int, currency: str) -> str:
        return show(value if signed else abs(value), currency)

    answer = {
        "id": entry.pk,
        "date": entry.date.isoformat(),
        "kind": entry.kind,
        "merchant": entry.merchant,
        "note": entry.note,
        "bank_text": entry.bank_text,
        "account": first.account.name,
        "amount": amount(first.amount, first.currency),
        "currency": first.currency,
    }
    if first.currency != book.home_currency:
        answer["home_amount"] = amount(first.home_amount, book.home_currency)
    if entry.original_currency:
        answer["original"] = {
            "amount": show(entry.original_amount, entry.original_currency),
            "currency": entry.original_currency,
        }
    others = postings[1:]
    if entry.kind == Entry.Kind.TRANSFER:
        answer["to_account"] = others[0].account.name
        answer["to_amount"] = amount(others[0].amount, others[0].currency)
        answer["to_currency"] = others[0].currency
    elif not signed:
        answer["lines"] = [
            {
                "category": side.category.name if side.category else None,
                "amount": amount(side.amount, side.currency),
            }
            | (
                {"home_amount": amount(side.home_amount, book.home_currency)}
                if side.currency != book.home_currency
                else {}
            )
            for side in others
            if side.account is None
        ]
        answer["category"] = answer["lines"][0]["category"] if len(answer["lines"]) == 1 else None
    return answer


def _category_sides(filters: Filters, lookup: Lookup) -> Q:
    """The category sides that a filter asks for. 'none' finds what has no category yet."""
    if filters.category is None:
        return Q(account=None)
    if str(filters.category).lower() == "none":
        return Q(account=None, category=None)
    return Q(category=lookup.find_category(filters.category))


def _filtered(book: Book, filters: Filters, lookup: Lookup) -> QuerySet[Entry]:
    entries = book.entries.filter(deleted=False)
    if filters.text:
        words = Q(merchant__icontains=filters.text) | Q(note__icontains=filters.text)
        entries = entries.filter(words | Q(bank_text__icontains=filters.text))
    if filters.shop is not None:
        key = "" if filters.shop == "none" else merchant_key(filters.shop)
        entries = entries.filter(merchant_key=key)
    if filters.kind:
        entries = entries.filter(kind=filters.kind)
    if filters.since:
        entries = entries.filter(date__gte=read_date(filters.since, lookup, "since"))
    if filters.until:
        entries = entries.filter(date__lte=read_date(filters.until, lookup, "until"))
    sides = Posting.objects.filter(entry=OuterRef("pk"))
    if filters.account is not None:
        account = lookup.find_account(filters.account)
        entries = entries.filter(Exists(sides.filter(account=account)))
    if filters.category is not None:
        in_category = sides.filter(_category_sides(filters, lookup))
        entries = entries.filter(Exists(in_category), kind__in=EDITABLE)
    if filters.event is not None:
        entries = entries.filter(event=lookup.find_event(filters.event))
    own = sides.filter(account__isnull=False)
    for value, name in ((filters.minimum, "minimum"), (filters.maximum, "maximum")):
        if value:
            limit = to_minor(value, book.home_currency, field=name)
            inside = Q(home_amount__gte=limit) | Q(home_amount__lte=-limit)
            if name == "maximum":
                inside = Q(home_amount__range=(-limit, limit))
            entries = entries.filter(Exists(own.filter(inside)))
    return entries


def _totals(book: Book, entries: QuerySet[Entry], wanted: Q) -> dict[str, str]:
    """Spending is money that went into categories, minus refunds. Moves do not count."""
    sides = Posting.objects.filter(wanted, entry__in=entries.values("pk"))
    sums = sides.aggregate(
        spent=Sum("home_amount", filter=Q(entry__kind__in=SPENDING)),
        income=Sum("home_amount", filter=Q(entry__kind=Entry.Kind.INCOME)),
    )
    home = book.home_currency
    return {"spent": show(sums["spent"] or 0, home), "income": show(-(sums["income"] or 0), home)}


def _read_mark(mark: str) -> tuple[date, int]:
    day, _, last = mark.partition("_")
    try:
        return date.fromisoformat(day), int(last)
    except ValueError:
        message = "Use the value of 'next' from the page before."
        raise Problem(message, field="after") from None


def find(book: Book, filters: Filters) -> dict[str, Any]:
    lookup = Lookup(book)
    matching = _filtered(book, filters, lookup)
    page = matching.order_by("-date", "-id")
    if filters.after:
        day, last = _read_mark(filters.after)
        page = page.filter(Q(date__lt=day) | Q(date=day, id__lt=last))
    rows = list(page[: filters.limit + 1])
    shown = rows[: filters.limit]
    more = len(rows) > filters.limit
    return {
        "entries": describe(book, shown),
        "totals": _totals(book, matching, _category_sides(filters, lookup)),
        "next": f"{shown[-1].date}_{shown[-1].pk}" if more else None,
    }


def history(entry: Entry) -> list[dict[str, Any]]:
    versions = entry.versions.select_related("action").order_by("id")
    return [
        {
            "action": step.action_id,
            "kind": step.action.kind,
            "by": step.action.by,
            "at": step.action.at,
        }
        for step in versions
    ]
