"""What a shared entry means in the books of the other people in the group.

Whoever records an entry keeps it. Everyone else who owes a part gets a copy with that part as
spending, and nothing about the accounts, notes or events of the others. A copy that needs one
of a person's own accounts is never written for them: it waits as a question until they say
which account it was.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace

from django.db.models import Q, Sum

from moneylamp.book.drafts import Draft, Side, merchant_key
from moneylamp.book.lookup import Lookup
from moneylamp.book.models import Account, Entry, HeldRow, Member, Share
from moneylamp.book.money import allocate, show
from moneylamp.problems import Problem


@dataclass(frozen=True)
class Shared:
    """One entry of another member, seen by `member`."""

    entry: Entry
    draft: Draft
    member: Member

    @property
    def owes(self) -> int:
        return sum(part.amount for part in self.draft.shares if part.member == self.member.pk)

    @property
    def pays(self) -> bool:
        return self.draft.paid_by_id == self.member.pk

    @property
    def lent(self) -> int:
        """How this changes what the group owes this member."""
        return (self.draft.total if self.pays else 0) - self.owes

    @property
    def needs_account(self) -> bool:
        return self.pays or self.draft.kind == Entry.Kind.TRANSFER

    @property
    def on_account(self) -> int:
        """What it does to the member's own account."""
        return -self.lent if self.draft.kind == Entry.Kind.TRANSFER else -self.draft.total

    @property
    def author(self) -> str:
        return self.entry.book.name


def shown_name(draft: Draft) -> str:
    """The bank's text can hold card numbers, so the others only see the words in it."""
    words = merchant_key(draft.bank_text).split()
    return draft.merchant or " ".join(word for word in words if word.isalpha()).title()


def _category(shared: Shared, lookup: Lookup) -> int | None:
    """What this person uses for the shop, or their category with the same name."""
    kind = "expense"
    if guess := lookup.guess_category(merchant_key(shown_name(shared.draft)), kind):
        return guess
    theirs = {side.category for side in shared.draft.sides} - {None}
    names = Lookup(shared.entry.book).categories if theirs else []
    name = next((item.name.lower() for item in names if item.pk in theirs), "")
    same = (c for c in lookup.categories if c.name.lower() == name and c.kind == kind)
    return next((category.pk for category in same if not category.hidden), None)


def copy_of(shared: Shared, lookup: Lookup, own: Account | None, old: Draft | None) -> Draft:
    """The member's side of it. `own` is their account, `old` the copy they already have."""
    draft, group = shared.draft, shared.member.account
    if own and own.currency != group.currency:
        raise Problem(f"Choose an account in {group.currency}.", field="account")
    if old:
        category = next((side.category for side in old.sides if side.account is None), None)
    else:
        category = _category(shared, lookup) if draft.kind != Entry.Kind.TRANSFER else None

    def side(amount: int, home: int, **where) -> Side:
        return Side(amount, group.currency, home, **where)

    money = -shared.on_account if own else 0
    home = lookup.to_home(money or shared.owes, group.currency, draft.date)
    if draft.kind == Entry.Kind.TRANSFER:
        both = (side(-money, -home, account=own.pk), side(money, home, account=group.pk))
        sides = both if money > 0 else both[::-1]
    elif own:
        weights = [abs(shared.owes), abs(shared.lent)]
        spent, rest = allocate(home, weights)
        sides = (
            side(-money, -home, account=own.pk),
            side(shared.owes, spent, category=category),
            side(shared.lent, rest, account=group.pk),
        )
    else:
        sides = (
            side(-shared.owes, -home, account=group.pk),
            side(shared.owes, home, category=category),
        )
    name = shown_name(draft)
    return Draft(
        date=draft.date,
        kind=draft.kind,
        sides=sides,
        merchant=name[:120],
        merchant_key=merchant_key(name),
        note=old.note if old else "",
        event_id=old.event_id if old else None,
        copy_of_id=shared.entry.pk,
    )


def own_account(copy: Draft, member: Member) -> int | None:
    accounts = {side.account for side in copy.sides} - {None, member.account_id}
    return next(iter(accounts), None)


def _question(shared: Shared) -> str:
    draft, member = shared.draft, shared.member
    amount = show(abs(shared.on_account), member.account.currency)
    if draft.kind == Entry.Kind.TRANSFER:
        if shared.on_account > 0:
            return f"{shared.author} paid you {amount}. Which account did it go to?"
        return f"You paid {shared.author} {amount}. From which account?"
    name, group = shown_name(draft) or "something", member.account.name
    if shared.on_account > 0:
        return f"You got {amount} back from {name}, for {group}. Which account did it go to?"
    return f"You paid {amount} for {name}, in {group}. From which account?"


def ask(shared: Shared) -> None:
    """Put the question under To check."""
    draft, account = shared.draft, shared.member.account
    row = {
        "date": draft.date.isoformat(),
        "description": shown_name(draft),
        "kind": draft.kind,
        "amount": show(abs(shared.on_account), account.currency),
    }
    question = {"row": row, "ask": _question(shared)[:300], "by": shared.author}
    HeldRow.objects.update_or_create(
        book=account.book,
        row_key=f"shared-{shared.entry.pk}",
        defaults=question | {"why": HeldRow.Why.ACCOUNT, "shared": shared.entry},
    )


def forget(shared: Shared) -> None:
    HeldRow.objects.filter(book=shared.member.account.book, shared=shared.entry).delete()


def involved(entry: Entry, *drafts: Draft | None) -> Iterator[Member]:
    """Everyone with a book of their own who paid or owes something, except the author."""
    people = {part.member for draft in drafts if draft for part in draft.shares}
    people |= {draft.paid_by_id for draft in drafts if draft}
    members = Member.objects.filter(pk__in=people).select_related("account__book")
    for member in members.order_by("pk"):
        if member.left:
            message = f"{member.name} has left the group, so this can no longer change."
            raise Problem(message, code="left_group", status=409)
        if member.account and member.account.book_id != entry.book_id:
            yield member


def looks_the_same(one: Draft | None, other: Draft | None) -> bool:
    """Whether the others in the group would see any difference."""
    seen = [
        (d.shares, d.paid_by_id, d.kind, d.date, shown_name(d)) if d and d.shares else None
        for d in (one, other)
    ]
    return seen[0] == seen[1]


def balance(member: Member, *, before: int | None = None) -> int:
    """What the group owes this member, or below zero, what the member owes the group."""
    shares = Share.objects.filter(entry__group=member.group_id)
    if before is not None:
        shares = shares.filter(entry__lt=before)
    sums = shares.aggregate(
        paid=Sum("amount", filter=Q(entry__paid_by=member)),
        owes=Sum("amount", filter=Q(member=member)),
    )
    return (sums["paid"] or 0) - (sums["owes"] or 0)


def _lent(copy: Draft, member: Member) -> int:
    return sum(side.amount for side in copy.sides if side.account == member.account_id)


def _same_money(copy: Draft, shared: Shared) -> bool:
    """The person's own account shows exactly what the author says was paid."""
    own = own_account(copy, shared.member)
    moved = sum(side.amount for side in copy.sides if side.account == own)
    same = (copy.kind, moved) == (shared.draft.kind, shared.on_account)
    return same and shared.needs_account


def next_copy(shared: Shared, copy: Draft | None, *, gone: bool) -> Draft | None:
    """What the member's copy must become, without touching an account of theirs."""
    member = shared.member
    if copy and own_account(copy, member):
        if gone or not _same_money(copy, shared):
            name = member.name
            message = (
                f"{name} has recorded this on an account. Ask {name} to delete it there first."
            )
            raise Problem(message, code="recorded_by_other", status=409)
        if _lent(copy, member) == shared.lent:
            return copy
        lookup = Lookup(member.account.book)
        own = next(one for one in lookup.accounts if one.pk == own_account(copy, member))
        sides = copy_of(shared, lookup, own, copy).sides
        return replace(copy, sides=sides).with_row_keys_of(copy)
    if gone or shared.needs_account or not shared.owes:
        return None
    return copy_of(shared, Lookup(member.account.book), None, copy)


def _fixed(copy: Draft) -> tuple:
    sides = [(side.amount, side.currency, side.account) for side in copy.sides]
    return copy.kind, copy.date, copy.merchant, sides


def check_own_change(shared: Shared, before: Draft | None, after: Draft | None) -> None:
    """A person decides about their category, note, event and account. The rest is the author's."""
    copy = after or before
    if own_account(copy, shared.member):
        same = _same_money(copy, shared) and _lent(copy, shared.member) == shared.lent
        fine = after is None or same
    elif shared.needs_account or not shared.owes:
        fine = after is None
    else:
        expected = copy_of(shared, Lookup(shared.member.account.book), None, after)
        fine = after is not None and _fixed(after) == _fixed(expected)
    if not fine:
        message = f"{shared.author} added this, so only {shared.author} can change it."
        raise Problem(message, code="recorded_by_other", status=409)
