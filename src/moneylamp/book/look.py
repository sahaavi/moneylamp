"""At most two things of a month that are worth a look. Plain rules, no guesses."""

from calendar import monthrange
from collections import defaultdict
from datetime import date
from statistics import median
from typing import Any

from django.db.models import Min, Sum

from moneylamp.book.bills import list_bills
from moneylamp.book.models import Bill, Book, Entry, Posting
from moneylamp.book.money import show
from moneylamp.book.setup import today
from moneylamp.book.summary import SPENT

CARDS = 2
FEWEST_MONTHS, MOST_MONTHS = 3, 6
MUCH = 1.25  # this much more than usual, or than the largest one before
NOTABLE = 0.05  # of what a usual month costs in total


def _month(index: int, until_day: int) -> tuple[date, date]:
    year, month = divmod(index, 12)
    last = monthrange(year, month + 1)[1]
    return date(year, month + 1, 1), date(year, month + 1, min(last, until_day))


def _spending(book: Book, since: date, until: date) -> list[dict[str, Any]]:
    """One row per purchase and category. A trip has a budget of its own, so it does not count."""
    rows = Posting.objects.filter(
        SPENT,
        entry__book=book,
        entry__event=None,
        entry__date__range=(since, until),
        account=None,
        category__isnull=False,
    )
    names = ("entry__merchant", "entry__bank_text", "entry__merchant_key", "category__name")
    return list(
        rows.values("entry", "entry__date", *names)
        .annotate(total=Sum("home_amount"))
        .order_by("entry")
    )


def _more_than_usual(rows: list[dict], months: list[tuple[date, date]]) -> list[dict]:
    """This month so far against the middle one of the months before, up to the same day."""
    spent: dict[str, list[int]] = defaultdict(lambda: [0] * len(months))
    for row in rows:
        for index, (first, last) in enumerate(months):
            if first <= row["entry__date"] <= last:
                spent[row["category__name"]][index] += row["total"]
    cards = []
    for name, (now, *before) in spent.items():
        usual = median(before)
        if now >= MUCH * usual:
            cards.append({"kind": "category", "name": name, "amount": now, "usual": round(usual)})
    return cards


def _largest(rows: list[dict], this_month: date, regular: set[str]) -> list[dict]:
    """A purchase that is clearly the largest one in its category, and was not refunded."""
    before: dict[str, list[int]] = defaultdict(list)
    now: dict[str, dict] = {}
    back: dict[str, int] = defaultdict(int)
    for row in rows:
        name = row["category__name"]
        if row["total"] < 0:
            back[row["entry__merchant_key"]] += row["total"]
        elif row["entry__date"] < this_month:
            before[name].append(row["total"])
        elif row["entry__merchant_key"] not in regular:
            now[name] = max(now.get(name, row), row, key=lambda one: one["total"])
    return [
        {
            "kind": "purchase",
            "name": row["entry__merchant"] or row["entry__bank_text"],
            "category": name,
            "entry": row["entry"],
            "amount": row["total"],
            "usual": max(before[name]),
        }
        for name, row in now.items()
        if len(before[name]) >= 5
        and row["total"] + back[row["entry__merchant_key"]] >= MUCH * max(before[name])
    ]


def look(book: Book, month: date | None = None) -> dict[str, Any]:
    now, home = today(book), book.home_currency
    month = (month or now).replace(day=1)
    index = month.year * 12 + month.month - 1
    until_day = now.day if month == now.replace(day=1) else 31
    bought = book.entries.filter(deleted=False, kind=Entry.Kind.EXPENSE)
    first = bought.aggregate(first=Min("date"))["first"] or now
    is_part = first.day > 7  # nobody buys something on the first of every month
    full = min(index - (first.year * 12 + first.month - 1) - is_part, MOST_MONTHS)
    answer = {"months_used": max(full, 0), "currency": home, "cards": []}
    if full < FEWEST_MONTHS:
        return answer
    months = [_month(index - back, until_day) for back in range(full + 1)]
    rows = _spending(book, months[-1][0], months[0][1])
    bills = list_bills(book)
    known = {bill["shop"] for bill in (*bills["bills"], *bills["found"])}
    known |= set(book.bills.exclude(every=Bill.NEVER).values_list("shop", flat=True))
    purchases = _largest(rows, month, known)
    named = {card["category"] for card in purchases}
    more = [c for c in _more_than_usual(rows, months) if c["name"] not in named]
    before = sum(row["total"] for row in rows if row["entry__date"] < month) / full
    cards = [c for c in (*purchases, *more) if c["amount"] - c["usual"] >= NOTABLE * before]
    cards.sort(key=lambda card: card["usual"] - card["amount"])
    raised = [
        {"kind": "bill", "name": bill["name"], "amount": bill["amount"], "usual": bill["before"]}
        | ({} if bill["currency"] == home else {"currency": bill["currency"]})
        for bill in (*bills["bills"], *bills["found"])
        if bill["before"] and bill["last"].startswith(f"{month:%Y-%m}")
    ]
    shown = [
        c | {"amount": show(c["amount"], home), "usual": show(c["usual"], home)} for c in cards
    ]
    return answer | {"cards": [*raised, *shown][:CARDS]}
