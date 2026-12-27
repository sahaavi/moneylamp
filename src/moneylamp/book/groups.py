"""Splitting costs with others: groups, who is in them, and settling up.

A group is only ever found through the account the person has for it, so nobody can ask for a
group they are not in. Joining is the consent: from then on, what others split counts.
"""

from collections import defaultdict
from typing import Any, Literal

from django.db import transaction
from django.db.models import Max, Sum
from pydantic import Field

from moneylamp.book import ledger
from moneylamp.book.copies import balance, shown_name
from moneylamp.book.drafts import EntryInput, build, read_date
from moneylamp.book.inputs import Input
from moneylamp.book.ledger import Change
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.models import Account, Action, Book, Entry, Group, HeldRow, Member, Share
from moneylamp.book.money import check_currency, show
from moneylamp.book.questions import check_not_asked
from moneylamp.book.setup import today
from moneylamp.book.splits import ME, find_person, member_of
from moneylamp.people.models import Invite, User
from moneylamp.problems import Problem

MAX_PEOPLE = 30


class GroupInput(Input):
    name: str
    people: list[str] = Field([], max_length=MAX_PEOPLE, description="Names of the others")
    currency: str | None = None
    rate: str | None = Field(None, description="Worth of 1 unit in home currency, if foreign")


class SettleInput(Input):
    person: Reference | None = Field(None, description="Only if there are several")
    group: Reference | None = Field(None, description="Only if there are several")
    amount: str | None = Field(None, description="Default: all that is open")
    direction: Literal["i_paid", "they_paid"] | None = Field(
        None, description="Default: who owes whom"
    )
    account: Reference = Field(description="The person's account the money left or reached")
    date: str | None = Field(None, description="YYYY-MM-DD. Default: today")


def _name(text: str, what: str) -> str:
    if not text or len(text) > 60:
        raise Problem(f"Give the {what} a name of up to 60 characters.", field="name")
    return text


def _open_account(book: Book, group: Group, rate: str | None) -> Account:
    lookup, now = Lookup(book), today(book)
    if rate is not None and group.currency != book.home_currency:
        lookup.save_rate(group.currency, now, rate)
    if lookup.rate(group.currency, now) is None:
        message = f"What is 1 {group.currency} worth in {book.home_currency}?"
        raise Problem(message, field="rate")
    return Account.objects.create(
        book=book,
        name=_free_name(book, group.name),
        kind=Account.Kind.GROUP,
        currency=group.currency,
    )


def _free_name(book: Book, name: str, but: int | None = None) -> str:
    """Their own account may have the name already, and nobody should have to rename that."""
    accounts = book.accounts.exclude(pk=but)
    taken = {other.lower() for other in accounts.values_list("name", flat=True)}
    names = [name, *(f"{name} {number}" for number in range(2, len(taken) + 3))]
    return next(one for one in names if one.lower() not in taken)


@transaction.atomic
def create_group(book: Book, data: GroupInput) -> Account:
    ledger.lock(book)
    name = _name(data.name, "group")
    group = Group.objects.create(
        name=name, currency=check_currency(data.currency or book.home_currency)
    )
    account = _open_account(book, group, data.rate)
    Member.objects.create(group=group, name=book.name[:60], account=account)
    for person in data.people:
        add_person(account, person)
    return account


def find_group(book: Book, account_id: int) -> Account:
    account = book.accounts.filter(pk=account_id, kind=Account.Kind.GROUP, closed=False).first()
    if account is None:
        raise Problem("This group does not exist.", code="not_found", status=404)
    return account


@transaction.atomic
def rename_group(account: Account, name: str) -> None:
    ledger.lock(account.book)
    group = member_of(account).group
    group.name = _name(name, "group")
    group.save(update_fields=["name"])
    for member in group.members.filter(left=False).exclude(account=None):
        theirs = member.account
        theirs.name = _free_name(theirs.book, name, but=theirs.pk)
        theirs.save(update_fields=["name"])


@transaction.atomic
def add_person(account: Account, name: str) -> Member:
    ledger.lock(account.book)
    group = member_of(account).group
    members = group.members.all()
    if len([member for member in members if not member.left]) >= MAX_PEOPLE:
        raise Problem(f"A group has up to {MAX_PEOPLE} people.", field="name")
    known = next((m for m in members if m.left and m.name.lower() == name.lower()), None)
    if known and known.account:
        raise Problem(f"{known.name} left this group. Start a new one together.", field="name")
    if known:
        known.left = False
        known.save(update_fields=["left"])
        return known
    if name.lower() in {ME, *(member.name.lower() for member in members)}:
        raise Problem(f"There is already someone called {name}.", field="name")
    name = _name(name, "person")
    return Member.objects.create(group=group, name=name)


def _find_member(account: Account, member_id: int) -> Member:
    members = member_of(account).group.members.filter(left=False)
    member = members.filter(pk=member_id).select_related("account__book").first()
    if member is None:
        raise Problem("This person is not in the group.", code="not_found", status=404)
    return member


@transaction.atomic
def remove_person(account: Account, member_id: int) -> None:
    """Leaving, or taking someone out. Only when nothing is owed, so no money is forgotten."""
    ledger.lock(account.book)
    member = _find_member(account, member_id)
    if open_amount := balance(member):
        amount = show(abs(open_amount), account.currency)
        verb = "is owed" if open_amount > 0 else "owes"
        raise Problem(f"Settle up first. {member.name} {verb} {amount}.", field="person")
    if member.account:
        waiting = HeldRow.objects.filter(
            book=member.account.book, shared__group=member.group_id, skipped=False
        )
        if waiting.exists():
            message = f"{member.name} still has a question about this group under To check."
            raise Problem(message, field="person")
        member.account.closed = True
        member.account.save(update_fields=["closed"])
    invite, member.invite, member.left = member.invite, None, True
    member.save(update_fields=["invite", "left"])
    if invite and invite.used_by is None:
        invite.delete()


@transaction.atomic
def invite_person(account: Account, member_id: int, invite: Invite) -> None:
    member = _find_member(account, member_id)
    if member.account:
        raise Problem(f"{member.name} has already joined.", field="person")
    old, member.invite = member.invite, invite
    member.save(update_fields=["invite"])
    if old:
        old.delete()


def invitation(user: User) -> Member | None:
    """The place in a group that waits for this person."""
    open_places = Member.objects.filter(invite__used_by=user, account=None, left=False)
    return open_places.select_related("group", "invite__created_by__book").order_by("pk").first()


@transaction.atomic
def join(book: Book, rate: str | None = None) -> Account:
    """From now on the group counts. What was split before becomes one starting balance."""
    if place := invitation(book.user):
        ledger.lock(book, place.invite.created_by.book)
    member = invitation(book.user)  # read again, now that nobody else can change it
    if member is None:
        raise Problem("There is no open invite.", code="not_found", status=404)
    if known := Member.objects.filter(group=member.group, account__book=book).first():
        host = member.invite.created_by.book.name
        message = "You are already in this group."
        if known.left:
            message = f"You left this group. Ask {host} to start a new one with you."
        raise Problem(message, code="exists", status=409)
    member.account = _open_account(book, member.group, rate)
    last = member.group.entries.aggregate(last=Max("pk"))["last"] or 0
    member.first_entry = last + 1
    member.save(update_fields=["account", "first_entry"])
    if balance(member):
        change = [ledger.opening(member)]
        ledger.commit(book, change, kind=Action.Kind.ADD, by=book.name)
    return member.account


def decline(user: User) -> None:
    Member.objects.filter(invite__used_by=user, account=None).update(invite=None)


def _payments(balances: dict[int, int]) -> list[tuple[int, int, int]]:
    """As few payments as possible: who owes most pays who is owed most, until all is even."""
    left = dict(balances)
    payments = []
    while any(left.values()):
        payer = min(left, key=lambda pk: (left[pk], pk))
        payee = max(left, key=lambda pk: (left[pk], -pk))
        amount = min(-left[payer], left[payee])
        payments.append((payer, payee, amount))
        left |= {payer: left[payer] + amount, payee: left[payee] - amount}
    return payments


def _balances(group: Group) -> dict[int, int]:
    balances = {member.pk: 0 for member in group.members.filter(left=False)}
    shares = Share.objects.filter(entry__group=group)
    for payer, amount in shares.values_list("entry__paid_by").annotate(Sum("amount")):
        if payer in balances:
            balances[payer] += amount
    for member, amount in shares.values_list("member").annotate(Sum("amount")):
        if member in balances:
            balances[member] -= amount
    return balances


def show_group(account: Account) -> dict[str, Any]:
    """Who is in it, who owes whom, and nothing about anyone's accounts."""
    me = member_of(account)
    members = list(me.group.members.filter(left=False).order_by("pk"))
    balances = _balances(me.group)
    names = {member.pk: member.name for member in members}
    currency = account.currency
    return {
        "id": account.pk,
        "name": account.name,
        "currency": currency,
        "balance": show(balances[me.pk], currency),
        "people": [
            {
                "id": member.pk,
                "name": member.name,
                "me": member == me,
                "joined": member.account_id is not None,
                "balance": show(balances[member.pk], currency),
            }
            for member in members
        ],
        "payments": [
            {
                "from": names[payer],
                "to": names[payee],
                "amount": show(amount, currency),
                "me": "pays" if payer == me.pk else "gets" if payee == me.pk else None,
            }
            for payer, payee, amount in _payments(balances)
        ],
    }


def list_groups(book: Book) -> list[dict[str, Any]]:
    accounts = book.accounts.filter(kind=Account.Kind.GROUP, closed=False).order_by("pk")
    return [show_group(account) for account in accounts]


def shared_entries(account: Account, *, limit: int = 50) -> list[dict[str, Any]]:
    """What the group split, newest first. `entry` is the person's own record of it, if any."""
    me = member_of(account)
    rows = me.group.entries.filter(deleted=False).select_related("paid_by", "book")
    rows = list(rows.order_by("-date", "-pk")[:limit])
    copies = me.account.book.entries.filter(copy_of__in=rows, deleted=False)
    own = dict(copies.values_list("copy_of", "pk"))
    shares = defaultdict(list)
    for share in Share.objects.filter(entry__in=rows).select_related("member").order_by("member"):
        shares[share.entry_id].append(share)

    def shown(entry: Entry) -> dict[str, Any]:
        parts, mine = shares[entry.pk], entry.book_id == account.book_id
        return {
            "id": entry.pk,
            "entry": entry.pk if mine else own.get(entry.pk),
            "date": entry.date.isoformat(),
            "kind": entry.kind,
            "name": shown_name(entry),
            "amount": show(abs(sum(part.amount for part in parts)), account.currency),
            "paid_by": entry.paid_by.name,
            "i_paid": entry.paid_by == me,
            "for": [part.member.name for part in parts],
            "my_part": show(
                abs(sum(part.amount for part in parts if part.member == me)), account.currency
            ),
        }

    return [shown(entry) for entry in rows]


def count_entries(account: Account) -> int:
    return member_of(account).group.entries.filter(deleted=False).count()


def _open_between(me: Member, other: Member) -> int:
    """What the other pays me when everyone settles up. Below zero, I pay."""
    for payer, payee, amount in _payments(_balances(me.group)):
        if (payer, payee) in {(me.pk, other.pk), (other.pk, me.pk)}:
            return amount if payee == me.pk else -amount
    return 0


@transaction.atomic
def settle(book: Book, data: SettleInput, *, by: str) -> Action:
    ledger.lock(book)
    lookup = Lookup(book)
    account = _only_group(book) if data.group is None else lookup.account(data.group, "group")
    if account.kind != Account.Kind.GROUP:
        raise Problem(f"{account.name} is not a group.", field="group")
    me = member_of(account)
    others = list(me.group.members.filter(left=False).exclude(pk=me.pk).order_by("pk"))
    if data.person is None and len(others) != 1:
        raise Problem("With whom? Give the name.", field="person")
    other = others[0] if data.person is None else find_person(others, me, data.person, "person")
    still_open = _open_between(me, other)
    if not still_open and (data.amount is None or data.direction is None):
        message = f"Nothing is open between you and {other.name}."
        raise Problem(message, field="person", code="nothing_to_do")
    i_paid = data.direction == "i_paid" if data.direction else still_open < 0
    if data.amount is None and i_paid != (still_open < 0):
        message = f"It is the other way round: {show(abs(still_open), account.currency)} is open."
        raise Problem(message, field="direction")
    own = lookup.account(data.account)
    sender, receiver = (own.pk, account.pk) if i_paid else (account.pk, own.pk)
    typed = EntryInput(
        kind="transfer",
        amount=data.amount or show(abs(still_open), account.currency),
        date=read_date(data.date, lookup, ahead=0).isoformat(),
        account=sender,
        to_account=receiver,
        person=other.pk,
    )
    draft = build(typed, lookup)
    check_not_asked(book, draft)
    return ledger.commit(book, [Change(None, draft)], kind=Action.Kind.ADD, by=by)


def _only_group(book: Book) -> Account:
    groups = list(book.accounts.filter(kind=Account.Kind.GROUP, closed=False))
    if len(groups) != 1:
        names = ", ".join(group.name for group in groups)
        raise Problem(f"Which group? {names}" if groups else "There is no group.", field="group")
    return groups[0]
