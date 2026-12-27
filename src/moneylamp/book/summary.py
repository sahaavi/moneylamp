"""Where the money went: one meaning of 'spent' for every page and every agent."""

from calendar import monthrange
from datetime import date, timedelta
from typing import Any, Literal

from django.db.models import Max, Q, QuerySet, Sum
from django.db.models.functions import TruncMonth
from pydantic import Field

from moneylamp.book.drafts import read_date
from moneylamp.book.entries import SPENDING
from moneylamp.book.inputs import Input
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.models import Book, Entry, Event, Posting
from moneylamp.book.money import show
from moneylamp.book.setup import today
from moneylamp.problems import Problem

SPENT = Q(entry__kind__in=SPENDING)
EARNED = Q(entry__kind=Entry.Kind.INCOME)
GROUPS = {
    "category": ("category__name", "category__group"),
    "merchant": ("entry__merchant_key",),
    "account": ("account__name",),
    "month": ("month",),
    "day": ("entry__date",),
    "event": ("entry__event__name",),
}
IN_ORDER = ("month", "day")


class SummaryInput(Input):
    period: str = Field("", description="A month like 2026-12, or a year like 2026")
    since: str | None = Field(None, alias="from", description="Or a first day, YYYY-MM-DD")
    until: str | None = Field(None, alias="to", description="and a last day")
    by: Literal["category", "merchant", "account", "month", "day", "event"] = "category"
    event: Reference | None = Field(None, description="Only this trip or project")
    of: Literal["spending", "income"] = "spending"
    compare: bool = Field(False, description="Also give the period before")
    limit: int = Field(25, ge=1, le=100)


def _read_period(data: SummaryInput, lookup: Lookup) -> tuple[date, date]:
    now = today(lookup.book)
    if data.since or data.until:
        since = read_date(data.since, lookup, "from") if data.since else date(1970, 1, 1)
        until = read_date(data.until, lookup, "to")
        if since > until:
            raise Problem("The first day is after the last day.", field="from")
        return since, until
    text = data.period or f"{now:%Y-%m}"
    try:
        year, _, month = text.partition("-")
        first, last = (int(month), int(month)) if month else (1, 12)
        since, until = date(int(year), first, 1), date(int(year), last, 1)
        if not 1970 <= since.year <= now.year + 10:
            raise ValueError
    except ValueError:
        raise Problem(f"{text!r} is not a period. Use 2026-12 or 2026.", field="period") from None
    until = until.replace(day=monthrange(until.year, until.month)[1])
    # A period that is still running ends today, so it can be compared with the same days before.
    return since, min(until, now) if since <= now else until


def _before(since: date, until: date) -> tuple[date, date]:
    """The period before: whole months become the months before, up to the same day."""
    if since.day != 1:
        length = until - since + timedelta(days=1)
        return since - length, until - length
    months = (until.year - since.year) * 12 + until.month - since.month + 1

    def earlier(day: date) -> date:
        year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
        last = monthrange(year, month + 1)[1]
        ends_month = day.day == monthrange(day.year, day.month)[1]
        return date(year, month + 1, last if ends_month else min(day.day, last))

    return earlier(since), earlier(until)


def _sides(book: Book, since: date, until: date, event: Event | None) -> QuerySet[Posting]:
    sides = Posting.objects.filter(entry__book=book, entry__date__range=(since, until))
    return sides.filter(entry__event=event) if event else sides


def _totals(book: Book, since: date, until: date, event: Event | None = None) -> dict[str, Any]:
    sums = _sides(book, since, until, event).filter(account=None)
    sums = sums.aggregate(
        spent=Sum("home_amount", filter=SPENT), income=Sum("home_amount", filter=EARNED)
    )
    spent, income = sums["spent"] or 0, -(sums["income"] or 0)
    home = book.home_currency
    return {
        "from": since.isoformat(),
        "to": until.isoformat(),
        "spent": show(spent, home),
        "income": show(income, home),
        "left": show(income - spent, home),
    }


def _grouped(
    book: Book, data: SummaryInput, since: date, until: date, event: Event | None
) -> dict[tuple, dict]:
    """Amount per group, positive for money that was spent, or that came in."""
    by_account = data.by == "account"
    wanted, sign = (SPENT, 1) if data.of == "spending" else (EARNED, -1)
    sides = _sides(book, since, until, event).filter(wanted, account__isnull=not by_account)
    if data.by == "month":
        sides = sides.annotate(month=TruncMonth("entry__date"))
    fields = GROUPS[data.by]
    rows = sides.values(*fields).annotate(
        total=Sum("home_amount"), shop=Max("entry__merchant"), text=Max("entry__bank_text")
    )
    sign = -sign if by_account else sign
    return {
        tuple(row[name] for name in fields): row | {"total": sign * row["total"]} for row in rows
    }


def _name(data: SummaryInput, key: tuple, row: dict) -> dict[str, str]:
    if data.by == "merchant":
        name = row["shop"] or row["text"]
        return {"name": name} if name else {"name": "No name", "group": ""}
    if data.by == "month":
        return {"name": f"{key[0]:%Y-%m}"}
    if data.by == "day":
        return {"name": key[0].isoformat()}
    if data.by == "category":
        return {"name": key[0], "group": key[1]} if key[0] else {"name": "No category", "group": ""}
    return {"name": key[0] or "No event"}


def summary(book: Book, data: SummaryInput) -> dict[str, Any]:
    lookup = Lookup(book)
    since, until = _read_period(data, lookup)
    event = None if data.event is None else lookup.find_event(data.event)
    home = book.home_currency
    now = _grouped(book, data, since, until, event)
    earlier = _before(since, until)
    compare = data.compare and data.by not in IN_ORDER
    before = _grouped(book, data, *earlier, event) if compare else {}
    largest_first = sorted(now, key=lambda key: (-now[key]["total"], str(key)))
    order = sorted(now) if data.by in IN_ORDER else largest_first
    rows = []
    for key in order[: data.limit]:
        row = _name(data, key, now[key]) | {"amount": show(now[key]["total"], home)}
        if compare:
            row["before"] = show(before[key]["total"] if key in before else 0, home)
        rows.append(row)
    answer = _totals(book, since, until, event) | {"currency": home, "by": data.by, "rows": rows}
    if len(order) > data.limit:
        rest = sum(now[key]["total"] for key in order[data.limit :])
        answer["not_shown"] = {"groups": len(order) - data.limit, "amount": show(rest, home)}
    if data.compare:
        answer["before"] = _totals(book, *earlier, event)
    return answer
