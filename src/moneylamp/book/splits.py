"""Who paid and who owes what, when an entry is shared with a group."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import gcd
from typing import Any

from django.db.models import Q
from pydantic import Field

from moneylamp.book.inputs import Input
from moneylamp.book.lookup import Lookup, Reference, pick
from moneylamp.book.models import Account, Group, Member
from moneylamp.book.money import allocate, show, to_minor
from moneylamp.problems import Problem

ME = "me"
WEIGHT_DECIMALS = 4


class SplitInput(Input):
    """Without parts, percent or amounts, everyone in the group owes the same."""

    group: Reference | None = Field(None, description="Only if there are several")
    paid_by: Reference | None = Field(
        None, description="A name, then leave out 'account'. Default: me"
    )
    parts: dict[str, str] | None = Field(
        None, description='{"me": "2", "Sam": "1"}. Who is not named owes nothing'
    )
    percent: dict[str, str] | None = Field(None, description="Adds up to 100")
    amounts: dict[str, str] | None = Field(None, description="Adds up to the amount")


@dataclass(frozen=True)
class Part:
    """What one member owes. Below zero for a refund."""

    member: int
    weight: int
    amount: int


@dataclass(frozen=True)
class Split:
    group: Group
    account: Account
    me: int
    payer: Member
    weights: Mapping[int, int]

    def parts(self, total: int) -> tuple[Part, ...]:
        amounts = allocate(total, list(self.weights.values()))
        rows = zip(self.weights.items(), amounts, strict=True)
        return tuple(Part(member, weight, amount) for (member, weight), amount in rows)


def member_of(account: Account) -> Member:
    return Member.objects.select_related("group").get(account=account)


def find_person(people: list[Member], me: Member, reference: Reference, field: str) -> Member:
    if str(reference).strip().lower() == ME:
        return me
    return pick(people, reference, what="person", field=field)


def _group_account(reference: Reference | None, lookup: Lookup) -> Account:
    if reference is not None:
        account = lookup.account(reference, "split")
        if account.kind != Account.Kind.GROUP:
            raise Problem(f"{account.name} is not a group.", field="split")
        return account
    groups = [a for a in lookup.accounts if a.kind == Account.Kind.GROUP and not a.closed]
    if len(groups) != 1:
        names = ", ".join(account.name for account in groups)
        hint = f"Which group? {names}" if groups else "There is no group yet."
        raise Problem(hint, field="split")
    return groups[0]


def _weight(text: str) -> int:
    try:
        number = Decimal(text.strip().removesuffix("%"))
    except InvalidOperation:
        raise Problem(f"{text!r} is not a number.", field="split") from None
    scaled = number.scaleb(WEIGHT_DECIMALS) if number.is_finite() else Decimal(-1)
    if scaled < 0 or scaled != scaled.to_integral_value() or scaled > 10**20:
        raise Problem(f"{text!r} cannot be a part.", field="split")
    return int(scaled)


def read_split(data: SplitInput, amount: str, lookup: Lookup) -> Split:
    account = _group_account(data.group, lookup)
    me = member_of(account)
    here = Q(left=False) | Q(pk__in=lookup.keep_members)
    people = list(me.group.members.filter(here).order_by("pk"))
    ways = [way for way in (data.parts, data.percent, data.amounts) if way is not None]
    if len(ways) > 1:
        raise Problem("Give only one of parts, percent and amounts.", field="split")
    if not ways:
        weights = {member.pk: 1 for member in people if not member.left}
    else:
        currency = me.group.currency
        read = _weight if data.amounts is None else lambda text: to_minor(text, currency)
        given = {find_person(people, me, name, "split").pk: read(v) for name, v in ways[0].items()}
        if len(given) != len(ways[0]):
            raise Problem("Name each person once.", field="split")
        weights = {member.pk: given[member.pk] for member in people if given.get(member.pk)}
    if not weights or any(weight < 0 for weight in weights.values()):
        raise Problem("Say who owes a part of this.", field="split")
    if data.percent is not None and sum(weights.values()) != 100 * 10**WEIGHT_DECIMALS:
        raise Problem("The percentages must add up to 100.", field="split")
    if data.amounts is not None and sum(weights.values()) != to_minor(amount, currency):
        raise Problem(f"The amounts must add up to {amount}.", field="split")
    payer = me if data.paid_by is None else find_person(people, me, data.paid_by, "paid_by")
    if set(weights) == {payer.pk}:
        raise Problem("Nobody else owes a part of this, so it is not shared.", field="split")
    if payer != me and me.pk not in weights:
        raise Problem("You have no part in this, so it does not belong here.", field="split")
    size = gcd(*weights.values())
    smallest = {member: weight // size for member, weight in weights.items()}
    return Split(me.group, account, me.pk, payer, smallest)


def tidy_split(parts: tuple[Part, ...], group: int, payer: int, lookup: Lookup) -> dict[str, Any]:
    """Who paid and who shares it, with every name, as the web form shows it."""
    me = Member.objects.select_related("account", "group").get(
        group=group, account__book=lookup.book
    )
    names = dict(me.group.members.values_list("pk", "name")) | {me.pk: ME}
    if len({part.weight for part in parts}) == 1:
        shares = {"parts": {names[part.member]: "1" for part in parts}}
    else:
        currency = me.group.currency
        shares = {"amounts": {names[p.member]: show(abs(p.amount), currency) for p in parts}}
    return {"group": me.account_id, "paid_by": names[payer]} | shares


def settled_with(parts: tuple[Part, ...], payer: int, lookup: Lookup) -> str:
    """The other person of a repayment, by name."""
    both = Member.objects.filter(pk__in=[payer, parts[0].member])
    return both.exclude(account__book=lookup.book).get().name


def someone_else_paid(data: SplitInput, lookup: Lookup) -> Account | None:
    """Then nothing moved on an own account, only on the one of the group, which this gives."""
    if data.paid_by is None:
        return None
    account = _group_account(data.group, lookup)
    me = member_of(account)
    payer = find_person(list(me.group.members.all()), me, data.paid_by, "paid_by")
    return None if payer == me else account


def read_settlement(
    sender: Account, receiver: Account, amount: int, person: Reference | None, lookup: Lookup
) -> tuple[Group, int, tuple[Part, ...]] | None:
    """Money to or from someone in a group is a move that changes what is owed."""
    groups = [a for a in (sender, receiver) if a.kind == Account.Kind.GROUP]
    if not groups:
        if person is not None:
            raise Problem("Only settling up in a group is with a person.", field="person")
        return None
    if len(groups) == 2:
        raise Problem("Settle up with one of your own accounts.", field="account")
    me = member_of(groups[0])
    here = Q(left=False) | Q(pk__in=lookup.keep_members)
    others = list(me.group.members.filter(here).exclude(pk=me.pk).order_by("pk"))
    if person is None and len(others) != 1:
        raise Problem("With whom? Give the name.", field="person")
    other = others[0] if person is None else find_person(others, me, person, "person")
    if other == me:
        raise Problem("Choose someone else.", field="person")
    payer, payee = (other, me) if sender == groups[0] else (me, other)
    return me.group, payer.pk, (Part(payee.pk, 1, amount),)
