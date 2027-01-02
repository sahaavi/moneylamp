"""Accounts and their balances. A card or loan shows what is owed as a positive number."""

from dataclasses import replace
from datetime import date
from typing import Literal

from django.db import transaction
from django.db.models import Count, Max, Q, Sum

from moneylamp.book import ledger
from moneylamp.book.drafts import balance_draft, read_date
from moneylamp.book.inputs import Input
from moneylamp.book.ledger import Change
from moneylamp.book.lookup import Lookup
from moneylamp.book.models import Account, Action, Book, Entry
from moneylamp.book.money import check_currency, convert, show, to_minor
from moneylamp.book.setup import today
from moneylamp.book.stated import DEPOSIT
from moneylamp.book.worth import moves
from moneylamp.problems import Problem

Kind = Literal["chequing", "savings", "cash", "card", "loan", "investment", "other"]


class AccountInput(Input):
    name: str
    kind: Kind = "chequing"
    currency: str | None = None
    balance: str | None = None
    as_of: str | None = None
    rate: str | None = None


class AccountChange(Input):
    name: str | None = None
    kind: Kind | None = None
    closed: bool | None = None


class BalanceInput(Input):
    balance: str
    date: str | None = None
    rate: str | None = None


def own_sign(account: Account) -> int:
    return -1 if account.is_debt else 1


def _check_name(book: Book, name: str, but: int | None = None) -> str:
    if not name or len(name) > 80:
        raise Problem("Give the account a name of up to 80 characters.", field="name")
    if book.accounts.filter(name__iexact=name).exclude(pk=but).exists():
        raise Problem(f"You already have an account called {name}.", field="name")
    return name


@transaction.atomic
def create_account(book: Book, data: AccountInput, *, by: str) -> Account:
    ledger.lock(book)
    account = Account.objects.create(
        book=book,
        name=_check_name(book, data.name),
        kind=data.kind,
        currency=check_currency(data.currency or book.home_currency),
    )
    lookup = Lookup(book)
    day = read_date(data.as_of, lookup, "as_of", ahead=0)
    if data.rate is not None and account.currency != book.home_currency:
        lookup.save_rate(account.currency, day, data.rate)
    if data.balance:
        amount = to_minor(data.balance, account.currency, field="balance") * own_sign(account)
        draft = balance_draft(account, amount, day, Entry.Kind.OPENING, lookup)
        draft = replace(draft, stated=amount)
        ledger.commit(book, [Change(None, draft)], kind=Action.Kind.ADD, by=by)
    return account


def get_account(book: Book, account_id: int) -> Account:
    account = book.accounts.filter(pk=account_id).first()
    if account is None:
        raise Problem("This account does not exist.", code="not_found", status=404)
    return account


def _check_own(account: Account) -> None:
    if account.kind == Account.Kind.GROUP:
        raise Problem("This belongs to a group. Change it on the page of the group.")


@transaction.atomic
def change_account(account: Account, data: AccountChange) -> Account:
    ledger.lock(account.book)
    _check_own(account)
    if data.name is not None:
        account.name = _check_name(account.book, data.name, but=account.pk)
    if data.kind is not None:
        account.kind = data.kind
    if data.closed is not None:
        account.closed = data.closed
    account.save()
    return account


def raw_balance(account: Account, day: date | None = None) -> int:
    if day:
        return sum(amount for *_, amount in moves(account.postings, day))
    return account.postings.aggregate(total=Sum("amount"))["total"] or 0


def _started(account: Account, day: date) -> bool:
    """A value is known by this day, or a deposit into an investment. What comes after is a change."""
    known = Q(entry__stated__isnull=False)
    if account.kind == Account.Kind.INVESTMENT:
        known |= DEPOSIT
    return account.postings.filter(known, entry__date__lte=day).exists()


@transaction.atomic
def set_balance(account: Account, data: BalanceInput, *, by: str) -> Action:
    """The real balance or value on a day. The difference is a correction, not spending.

    The oldest one is the starting balance, but not of an investment that had a deposit before. All
    later ones are corrections.
    """
    ledger.lock(account.book)
    account.refresh_from_db(fields=["kind"])  # it may have changed while this waited
    _check_own(account)
    lookup = Lookup(account.book)
    day = read_date(data.date, lookup, ahead=0)
    if data.rate is not None and account.currency != account.book.home_currency:
        lookup.save_rate(account.currency, day, data.rate)
    wanted = to_minor(data.balance, account.currency, field="balance") * own_sign(account)
    difference = wanted - raw_balance(account, day)
    same = Entry.objects.filter(postings__account=account, date=day, stated=wanted, deleted=False)
    if not difference and same.exists():
        raise Problem("The balance is already right.", code="nothing_to_do", field="balance")
    kinds, changes = Entry.Kind, []
    openings = Entry.objects.filter(postings__account=account, kind=kinds.OPENING)
    later = list(openings.filter(date__gt=day))
    kind = kinds.OPENING if later or not _started(account, day) else kinds.CORRECTION
    for entry, draft in zip(later, ledger.drafts_of(later).values(), strict=True):
        changes.append(Change(entry, replace(draft, kind=kinds.CORRECTION)))
    draft = replace(balance_draft(account, difference, day, kind, lookup), stated=wanted)
    changes.append(Change(None, draft))
    return ledger.commit(account.book, changes, kind=Action.Kind.ADD, by=by)


def overview(book: Book) -> dict:
    """Every account with today's balance, and what everything is worth together."""
    lookup, now = Lookup(book), today(book)
    home, known = book.home_currency, Q(postings__entry__date__lte=now)
    kinds = (Entry.Kind.OPENING, Entry.Kind.TRANSFER)
    own = Q(postings__entry__kind__in=kinds) | Q(postings__entry__starts=True)
    accounts = book.accounts.annotate(
        total=Sum("postings__amount", filter=known),
        entry_count=Count("postings"),
        put_in=Sum("postings__amount", filter=known & own),
        valued_on=Max(
            "postings__entry__date", filter=known & Q(postings__entry__stated__isnull=False)
        ),
        last_entry=Max("postings__entry__date"),
    ).order_by("closed", "pk")
    rows, own, owed = [], 0, 0
    for account in accounts:
        total = account.total or 0
        rate = lookup.rate(account.currency, now)
        worth = convert(total, account.currency, home, rate) if rate else 0
        own, owed = own + max(worth, 0), owed - min(worth, 0)
        rows.append(
            {
                "id": account.pk,
                "name": account.name,
                "kind": account.kind,
                "currency": account.currency,
                "balance": show(total * own_sign(account), account.currency),
                "home_balance": show(worth * own_sign(account), home),
                "owed": account.is_debt,
                "closed": account.closed,
                "entry_count": account.entry_count,
                "last_entry": account.last_entry,
            }
        )
        if account.kind == Account.Kind.INVESTMENT:
            valued_on = account.valued_on and account.valued_on.isoformat()
            put_in = show(account.put_in or 0, account.currency)
            rows[-1] |= {"put_in": put_in, "valued_on": valued_on}
    totals = {"own": show(own, home), "owe": show(owed, home), "net": show(own - owed, home)}
    return {"accounts": rows, "totals": totals, "currency": home}
