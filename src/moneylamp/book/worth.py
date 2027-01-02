"""What everything was worth at the end of each month, and is worth today."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from itertools import accumulate
from typing import Any

from django.db.models import Case, Exists, F, Min, OuterRef, Q, QuerySet, Subquery, Sum, When
from django.db.models.functions import TruncMonth

from moneylamp.book.lookup import Lookup
from moneylamp.book.models import Account, Book, Entry, Posting
from moneylamp.book.money import convert, show
from moneylamp.book.setup import today

# A starting balance was there before the first entry, even when it was given for a later day.
_FIRST = Posting.objects.filter(account=OuterRef("account")).order_by("entry__date")
_COUNTS_FROM = Case(
    When(entry__kind=Entry.Kind.OPENING, then=Subquery(_FIRST.values("entry__date")[:1])),
    default=F("entry__date"),
)
# A deposit or a value. The first value of an investment is its start when neither is before it.
STARTED = Q(entry__kind=Entry.Kind.TRANSFER, amount__gt=0) | Q(entry__stated__isnull=False)


def dated(postings: QuerySet[Posting]) -> QuerySet[Posting]:
    """With the day from which each amount counts."""
    return postings.annotate(day=_COUNTS_FROM)


def put_in(postings: QuerySet[Posting]) -> QuerySet[Posting]:
    """Money that was moved into an investment. All other changes of its value are growth."""
    day, entry = OuterRef("entry__date"), OuterRef("entry")
    older = Q(entry__date__lt=day) | Q(entry__date=day, entry__lt=entry)
    before = Posting.objects.filter(STARTED, older, account=OuterRef("account"))
    start = Q(entry__kind=Entry.Kind.CORRECTION) & ~Exists(before)
    return postings.filter(Q(entry__kind__in=(Entry.Kind.OPENING, Entry.Kind.TRANSFER)) | start)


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
    sides = dated(Posting.objects.filter(entry__book=book).exclude(account=None))
    sums = sides.filter(day__lte=now).annotate(month=TruncMonth("day"))
    sums = sums.values("month", "account__pk")
    sums = sums.annotate(total=Sum("amount")).order_by("month")
    currencies = dict(book.accounts.values_list("pk", "currency"))
    moved: dict[date, list[tuple[int, int]]] = defaultdict(list)
    for row in sums:
        moved[row["month"]].append((row["account__pk"], row["total"]))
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


def _by_day(postings: QuerySet[Posting], days: list[date]) -> list[int]:
    """The sum up to the end of each day."""
    before = postings.filter(day__lt=days[0]).aggregate(total=Sum("amount"))["total"] or 0
    rows = postings.filter(day__gte=days[0]).values_list("day")
    moved = dict(rows.annotate(total=Sum("amount")))
    return list(accumulate((moved.get(day, 0) for day in days), initial=before))[1:]


def balances(account: Account, days: int = 90) -> dict[str, Any]:
    """The balance at the end of each day. A card or loan shows what was owed."""
    invested = account.kind == Account.Kind.INVESTMENT
    if invested:
        days = 365  # its value is known once a month or less
    now, sign = today(account.book), -1 if account.is_debt else 1
    postings = dated(account.postings).filter(day__lte=now)
    first = postings.aggregate(first=Min("day"))["first"] or now
    since = max(first, now - timedelta(days=days - 1))
    dates = [since + timedelta(days=number) for number in range((now - since).days + 1)]

    def shown(postings: QuerySet[Posting]) -> list[str]:
        return [show(sign * amount, account.currency) for amount in _by_day(postings, dates)]

    columns = {"date": [day.isoformat() for day in dates], "balance": shown(postings)}
    if invested:
        columns["put_in"] = shown(put_in(postings))
    rows = [dict(zip(columns, row, strict=True)) for row in zip(*columns.values(), strict=True)]
    return {"currency": account.currency, "rows": rows}
