"""Shared payments that wait for the account they were on, and what may answer them.

Another person recorded that this one paid, or was paid. Only a statement row that clearly speaks
of it answers by itself. An entry that merely looks like it is shown next to the question.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import timedelta

from django.db.models import QuerySet

from moneylamp.book import copies, ledger
from moneylamp.book.copies import Shared
from moneylamp.book.drafts import Draft, merchant_key
from moneylamp.book.ledger import Change
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.matching import Row
from moneylamp.book.models import Account, Action, Book, Entry, HeldRow, Posting
from moneylamp.problems import Problem

NEAR = timedelta(days=7)
Kind = Entry.Kind


def _open(book: Book, days: Sequence) -> list[HeldRow]:
    near = (min(days) - NEAR, max(days) + NEAR)
    held = book.held_rows.filter(why=HeldRow.Why.ACCOUNT, shared__date__range=near)
    return list(held.select_related("shared__book").order_by("shared__date", "pk"))


def _kinds(shared: Shared) -> set[str]:
    """How the person may have recorded it, before they knew it was shared."""
    return {Kind.INCOME, Kind.REFUND} if shared.on_account > 0 else {Kind.EXPENSE}


def _is_shared(draft: Draft, shared: Shared) -> bool:
    """The same group, the same payer, and for a payment the same two people."""
    theirs = shared.draft
    both = (draft.group_id, draft.kind, draft.paid_by_id)
    if not draft.shares or both != (theirs.group_id, theirs.kind, theirs.paid_by_id):
        return False
    return draft.kind != Kind.TRANSFER or draft.shares[0].member == theirs.shares[0].member


def _speaks_of(draft: Draft, shared: Shared) -> bool:
    """The bank's text names the person who was paid or who paid, or the same shop."""
    if draft.shares or draft.kind not in _kinds(shared):
        return False
    if shared.draft.kind == Kind.TRANSFER:
        words = merchant_key(f"{draft.merchant} {draft.bank_text}").split()
        return merchant_key(shared.author).split()[0] in words
    name = merchant_key(copies.shown_name(shared.draft))
    return bool(name) and name == draft.merchant_key


def _with_category(draft: Draft, category: int | None) -> Draft:
    if category is None or draft.kind == Kind.TRANSFER:
        return draft
    sides = (side if side.account else replace(side, category=category) for side in draft.sides)
    return replace(draft, sides=tuple(sides))


def _category(draft: Draft) -> int | None:
    return next((side.category for side in draft.sides if side.account is None), None)


def answered_by(
    book: Book, rows: Sequence[Row], *, decided: bool = False
) -> list[tuple[Row, HeldRow]]:
    """Statement rows that answer a question. `decided`: the person chose what the row is."""
    if not rows:
        return []
    questions = [
        (question, ledger.shared_with(book, question.shared_id))
        for question in _open(book, [row.draft.date for row in rows])
    ]
    lookup, found = Lookup(book), []
    for row in rows:
        for question, shared in questions:
            same = (shared.on_account, shared.member.account.currency)
            near = abs(shared.draft.date - row.draft.date) <= NEAR
            if not near or same != (row.side.amount, row.side.currency):
                continue
            named = not decided and row.choice != "keep" and _speaks_of(row.draft, shared)
            if named or _is_shared(row.draft, shared):
                draft = copies.copy_of(shared, lookup, row.account, None)
                draft = replace(draft, date=row.draft.date, bank_text=row.draft.bank_text)
                draft = _with_category(draft, _category(row.draft))
                found.append((replace(row, draft=draft).with_key(row.key), question))
                questions.remove((question, shared))
                break
    return found


def check_not_asked(book: Book, draft: Draft) -> None:
    """Someone in the group recorded this first, so it would count twice."""
    for question in _open(book, [draft.date]) if draft.shares else []:
        shared = ledger.shared_with(book, question.shared_id)
        if abs(shared.draft.total) == abs(draft.total) and _is_shared(draft, shared):
            message = f"{shared.author} recorded this already. Answer it under To check."
            raise Problem(message, code="already_there", status=409)


def _similar(shared: Shared) -> QuerySet[Posting]:
    day, currency = shared.draft.date, shared.member.account.currency
    return Posting.objects.filter(
        account__book=shared.member.account.book,
        account__currency=currency,
        amount=shared.on_account,
        entry__date__range=(day - NEAR, day + NEAR),
        entry__kind__in=_kinds(shared),
        entry__copy_of=None,
        entry__group=None,
    ).select_related("entry", "account")


def similar_entry(book: Book, item: HeldRow) -> Entry | None:
    """An entry of this person that may be the same payment. They decide."""
    shared = ledger.shared_with(book, item.shared_id)
    found = sorted(
        _similar(shared), key=lambda one: (abs(one.entry.date - shared.draft.date), one.pk)
    )
    return found[0].entry if found else None


def answer(
    book: Book, item: HeldRow, changes: dict[str, Reference], same: int | None, *, by: str
) -> Action:
    """The person says which account it was, or which entry they already have for it."""
    lookup, shared = Lookup(book), ledger.shared_with(book, item.shared_id)
    category = None
    if changes.get("category") is not None:
        category = lookup.category(changes["category"], "expense").pk
    if same is not None:
        return _use_entry(book, shared, same, category, lookup, by=by)
    if changes.get("account") is None:
        raise Problem("Which account was it?", field="account")
    account = lookup.account(changes["account"])
    if account.kind == Account.Kind.GROUP:
        raise Problem("Choose one of your own accounts.", field="account")
    draft = _with_category(copies.copy_of(shared, lookup, account, None), category)
    return ledger.commit(book, [Change(None, draft)], kind=Action.Kind.ADD, by=by)


def _use_entry(
    book: Book, shared: Shared, same: int, category: int | None, lookup: Lookup, *, by: str
) -> Action:
    posting = _similar(shared).filter(entry=same).first()
    if posting is None:
        raise Problem("This entry is not the same payment.", field="same")
    entry = posting.entry
    before = ledger.drafts_of([entry])[entry.pk]
    draft = copies.copy_of(shared, lookup, posting.account, None)
    draft = replace(
        _with_category(draft, category or _category(before)),
        date=before.date,
        bank_text=before.bank_text,
        note=before.note,
        event_id=before.event_id,
    ).with_row_keys_of(before)
    return ledger.commit(book, [Change(entry, draft)], kind=Action.Kind.EDIT, by=by)
