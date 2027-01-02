"""What everything was worth at the end of each month, and is worth today."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from itertools import accumulate
from typing import Any
from zoneinfo import ZoneInfo

from django.db.models import Case, OuterRef, Q, QuerySet, Subquery, Sum, When
from django.db.models.functions import TruncDate, TruncMonth

from moneylamp.book.lookup import Lookup
from moneylamp.book.models import Account, Book, Entry, Posting, Version
from moneylamp.book.money import convert, show
from moneylamp.book.setup import today

DEPOSIT = Q(entry__kind=Entry.Kind.TRANSFER, amount__gt=0)
VALUE = Q(entry__stated__isnull=False)
# Money that was moved into an investment. All other changes of its value are growth.
PUT_IN = (Entry.Kind.OPENING, Entry.Kind.TRANSFER)
_GIVEN_AT = Version.objects.filter(entry=OuterRef("entry")).order_by("pk").values("action__at")


def first_known(book: Book, **only: Any) -> QuerySet[Posting]:
    """The first deposit or value of each investment. When it is a value, that is the start.

    On one day the order is that of `stated._before()`: a value has in it what was recorded until
    then, and when it was given for a past day, all that happened on that day.
    """
    given = TruncDate(Subquery(_GIVEN_AT[:1]), tzinfo=ZoneInfo(book.time_zone))
    past = Case(When(entry__kind=Entry.Kind.CORRECTION, entry__date__lt=given, then=1), default=0)
    known = Posting.objects.filter(DEPOSIT | VALUE, entry__book=book, **only)
    known = known.filter(account__kind=Account.Kind.INVESTMENT)
    return known.order_by("account", "entry__date", past, "entry").distinct("account").values("pk")


def is_start(book: Book, **only: Any) -> Q:
    """What was there before the first entry, even when it was given for a later day."""
    return Q(entry__kind=Entry.Kind.OPENING) | Q(VALUE, pk__in=first_known(book, **only))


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
    sides = Posting.objects.filter(entry__book=book, entry__date__lte=now).exclude(account=None)
    sums = sides.annotate(month=TruncMonth("entry__date"), start=is_start(book))
    sums = sums.values_list("account", "month", "start").annotate(Sum("amount")).order_by("month")
    currencies = dict(book.accounts.values_list("pk", "currency"))
    moved: dict[date, list[tuple[int, int]]] = defaultdict(list)
    first: dict[int, date] = {}
    for account, month, start, amount in sums:
        first.setdefault(account, month)
        moved[first[account] if start else month].append((account, amount))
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
    """The balance at the end of each day. A card or loan shows what was owed.

    One query reads it all, so what is recorded meanwhile cannot look like growth.
    """
    invested = account.kind == Account.Kind.INVESTMENT
    if invested:
        days = 365  # its value is known once a month or less
    book, now, sign = account.book, today(account.book), -1 if account.is_debt else 1
    sides = account.postings.filter(entry__date__lte=now)
    sums = sides.annotate(start=is_start(book, account=account)).order_by("entry__date")
    sums = list(sums.values_list("entry__date", "start", "entry__kind").annotate(Sum("amount")))
    first = sums[0][0] if sums else now
    total, put_in = defaultdict(int), defaultdict(int)
    for day, start, kind, amount in sums:
        total[first if start else day] += amount
        if start or kind in PUT_IN:
            put_in[first if start else day] += amount
    since = max(first, now - timedelta(days=days - 1))
    dates = [since + timedelta(days=number) for number in range((now - since).days + 1)]

    def shown(moved: dict[date, int]) -> list[str]:
        return [show(sign * amount, account.currency) for amount in _by_day(moved, dates)]

    columns = {"date": [day.isoformat() for day in dates], "balance": shown(total)}
    if invested:
        columns["put_in"] = shown(put_in)
    rows = [dict(zip(columns, row, strict=True)) for row in zip(*columns.values(), strict=True)]
    return {"currency": account.currency, "rows": rows}
