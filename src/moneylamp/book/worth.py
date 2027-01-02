"""What everything was worth at the end of each month, and is worth today."""

from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterator
from datetime import date, timedelta
from itertools import accumulate
from typing import Any

from django.db.models import Q, QuerySet, Sum

from moneylamp.book.lookup import Lookup
from moneylamp.book.models import Account, Book, Entry, Posting
from moneylamp.book.money import convert, show
from moneylamp.book.setup import today

# What was there before the first entry. `stated.keep` says which correction is one.
START = Q(entry__kind=Entry.Kind.OPENING) | Q(entry__starts=True)
# Money that was moved into an investment. All other changes of its value are growth.
PUT_IN = START | Q(entry__kind=Entry.Kind.TRANSFER)


def moves(postings: QuerySet[Posting], until: date) -> Iterator[tuple[int, date, bool, int]]:
    """What each day brought to each account, and if it was put in.

    A start counts from the first day of its account, even when it was given for a later day. One
    query reads it all, so what is recorded meanwhile cannot look like growth.
    """
    sums = postings.annotate(start=START, put_in=PUT_IN).order_by("entry__date")
    sums = sums.values_list("account", "entry__date", "start", "put_in").annotate(Sum("amount"))
    first: dict[int, date] = {}
    for account, day, start, put_in, amount in sums:
        first.setdefault(account, day)
        counts = first[account] if start else day
        if counts <= until:
            yield account, counts, bool(put_in), amount


def _month_ends(first: date, last: date) -> list[date]:
    months = range(first.year * 12 + first.month - 1, last.year * 12 + last.month)
    ends = []
    for index in months:
        year, month = divmod(index, 12)
        ends.append(date(year, month + 1, monthrange(year, month + 1)[1]))
    return [*ends[:-1], last]


def worth(book: Book, months: int = 12) -> dict[str, Any]:
    """Each account keeps its own currency until the end of the month, then the rate of that day."""
    now, lookup, home = today(book), Lookup(book), book.home_currency
    sides = Posting.objects.filter(entry__book=book).exclude(account=None)
    currencies = dict(book.accounts.values_list("pk", "currency"))
    moved: dict[date, list[tuple[int, int]]] = defaultdict(list)
    for account, day, _, amount in moves(sides, now):
        moved[day.replace(day=1)].append((account, amount))
    if not moved:
        return {"currency": home, "rows": []}
    balances, rows = dict.fromkeys(currencies, 0), []
    for day in _month_ends(min(moved), now):
        for account, amount in moved[day.replace(day=1)]:
            balances[account] += amount
        values = [
            convert(balance, currencies[account], home, lookup.rate(currencies[account], day))
            for account, balance in balances.items()
            if balance
        ]
        own = sum(value for value in values if value > 0)
        net = sum(values)
        rows.append(
            {
                "date": day.isoformat(),
                "net": show(net, home),
                "own": show(own, home),
                "owe": show(own - net, home),
            }
        )
    return {"currency": home, "rows": rows[-months:]}


def _by_day(moved: dict[date, int], days: list[date]) -> list[int]:
    """The sum up to the end of each day."""
    before = sum(amount for day, amount in moved.items() if day < days[0])
    return list(accumulate((moved.get(day, 0) for day in days), initial=before))[1:]


def balances(account: Account, days: int = 90) -> dict[str, Any]:
    """The balance at the end of each day. A card or loan shows what was owed."""
    invested = account.kind == Account.Kind.INVESTMENT
    if invested:
        days = 365  # its value is known once a month or less
    now, sign = today(account.book), -1 if account.is_debt else 1
    total, put_in = defaultdict(int), defaultdict(int)
    for _, day, own, amount in moves(account.postings, now):
        total[day] += amount
        put_in[day] += amount if own else 0
    first = min(total, default=now)
    since = max(first, now - timedelta(days=days - 1))
    dates = [since + timedelta(days=number) for number in range((now - since).days + 1)]

    def shown(moved: dict[date, int]) -> list[str]:
        return [show(sign * amount, account.currency) for amount in _by_day(moved, dates)]

    columns = {"date": [day.isoformat() for day in dates], "balance": shown(total)}
    if invested:
        columns["put_in"] = shown(put_in)
    rows = [dict(zip(columns, row, strict=True)) for row in zip(*columns.values(), strict=True)]
    return {"currency": account.currency, "rows": rows}
