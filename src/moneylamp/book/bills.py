"""Bills and subscriptions, found by their rhythm and price. The person says which ones are."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from statistics import median
from typing import Any, Literal

from django.db.models import Max, Min, Sum

from moneylamp.book.drafts import merchant_key
from moneylamp.book.inputs import Input
from moneylamp.book.models import Bill, Book, Entry, Posting
from moneylamp.book.money import show
from moneylamp.book.setup import today
from moneylamp.problems import Problem

LOOK_BACK = timedelta(days=800)  # a yearly bill shows after its second year
# Days between two payments, how far off they may be, and how many of them make a month.
EVERY = {
    "week": (7, 1, 52 / 12),
    "2 weeks": (14, 2, 26 / 12),
    "month": (30.4, 4, 1),
    "quarter": (91.3, 10, 1 / 3),
    "year": (365.2, 15, 1 / 12),
}
MONTHS = {"month": 1, "quarter": 3, "year": 12}
SAME = 0.02  # a price that moves less than this is the same price
MOST_CHANGE = 0.35  # a power bill varies this much, shopping varies more
MORE = 1.08  # from here on, a bill went up


class BillInput(Input):
    shop: str
    every: Literal["week", "2 weeks", "month", "quarter", "year", "never"] | None = None


@dataclass(frozen=True)
class Payment:
    day: date
    amount: int
    home: int = 0


def _is_same(amounts: Sequence[int]) -> bool:
    return max(amounts) - min(amounts) <= SAME * median(amounts)


def _is_over(every: str, last: date, now: date) -> bool:
    days, off, _ = EVERY[every]
    return (now - last).days > days + 2 * off + 3


def rhythm(payments: Sequence[Payment]) -> str | None:
    """How often it comes, if it comes regularly at a steady price."""
    if len(payments) < 2:
        return None
    gaps = [(after.day - before.day).days for before, after in pairwise(payments)]
    amounts = [payment.amount for payment in payments]
    middle, usual = median(gaps), median(amounts)
    every = next((name for name, (days, off, _) in EVERY.items() if abs(middle - days) <= off), "")
    if not every:
        return None
    days, off, _ = EVERY[every]
    on_time = sum(abs(gap - days) <= off for gap in gaps) / len(gaps)
    spread = 1.4826 * median(abs(amount - usual) for amount in amounts) / usual
    enough = 4 if days < 28 else 2
    needs_same = days < 28 or len(payments) == 2
    if on_time < 0.75 or spread > MOST_CHANGE or len(payments) < enough:
        return None
    return None if needs_same and not _is_same(amounts) else every


def _with_new_price(same: list[Payment], payments: Sequence[Payment], every: str) -> list[Payment]:
    """A payment that comes when the next one is due is the same bill, even if it went up."""
    days, off, _ = EVERY[every]
    for payment in payments:
        last = same[-1]
        is_due = abs((payment.day - last.day).days - days) <= off
        if is_due and abs(payment.amount - last.amount) <= MOST_CHANGE * last.amount:
            same = [*same, payment]
    return same


def find(payments: Sequence[Payment]) -> tuple[str, Sequence[Payment]] | None:
    """The rhythm of a shop, or of one price in it: a membership at a shop for other things."""
    if every := rhythm(payments):
        return every, payments
    prices = defaultdict(list)
    for payment in payments:
        prices[payment.amount].append(payment)
    groups = [same for same in prices.values() if len(same) >= 3]
    for same in sorted(groups, key=lambda same: same[-1].day, reverse=True):
        if (every := rhythm(same)) in {"month", "year"}:
            return every, _with_new_price(same, payments, every)
    return None


def next_day(every: str, last: date) -> date:
    if every not in MONTHS:
        return last + timedelta(days=EVERY[every][0])
    year, month = divmod(last.year * 12 + last.month - 1 + MONTHS[every], 12)
    first = date(year, month + 1, 1)
    longest = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return min(first + timedelta(days=last.day - 1), longest)


def _payments(book: Book, now: date) -> dict[str, dict[str, list[Payment]]]:
    """What was spent in each shop, in each currency, oldest first."""
    rows = Posting.objects.filter(
        entry__book=book,
        entry__kind=Entry.Kind.EXPENSE,
        entry__date__range=(now - LOOK_BACK, now),
        account=None,
    ).exclude(entry__merchant_key="")
    rows = rows.values_list("entry__merchant_key", "currency", "entry__date", "entry")
    rows = rows.annotate(total=Sum("amount"), home=Sum("home_amount"))
    shops: dict = defaultdict(lambda: defaultdict(list))
    for shop, currency, day, _, amount, home in rows.order_by("entry__date", "entry"):
        if amount > 0:
            shops[shop][currency].append(Payment(day, amount, home))
    return shops


def _regular(currencies: dict[str, list[Payment]]) -> tuple[str, str | None, Sequence[Payment]]:
    """A shop has one bill: in the currency that has a rhythm, or else in the one used most."""
    found = {currency: find(payments) for currency, payments in currencies.items()}
    best = max(currencies, key=lambda currency: (bool(found[currency]), len(currencies[currency])))
    every, payments = found[best] or (None, currencies[best])
    return best, every, payments


def _price(payments: Sequence[Payment]) -> tuple[int, int | None]:
    """What the next one will cost, and what it was before it went up."""
    amounts = [payment.amount for payment in payments]
    before = amounts[-7:-1]
    if not before:
        return amounts[-1], None
    if not _is_same(before):
        return round(median(amounts[-3:])), None
    usual = round(median(before))
    return amounts[-1], usual if amounts[-1] >= MORE * usual else None


def _soonest(bill: dict[str, Any]) -> tuple[str, str]:
    return bill["next"] or "9999", bill["name"]


def list_bills(book: Book) -> dict[str, Any]:
    """`bills` are what the person said yes to, `found` what the app thinks is one."""
    now, home = today(book), book.home_currency
    said = dict(book.bills.values_list("shop", "every"))
    names = Entry.objects.filter(book=book, deleted=False, kind=Entry.Kind.EXPENSE)
    names = names.values("merchant_key").annotate(name=Max("merchant"), text=Max("bank_text"))
    names = {row["merchant_key"]: row["name"] or row["text"] for row in names}
    bills, found, monthly = [], [], 0
    for shop, currencies in _payments(book, now).items():
        currency, every, regular = _regular(currencies)
        every, last = said.get(shop) or every, regular[-1]
        if every is None or every == Bill.NEVER:
            continue
        ended = _is_over(every, last.day, now)
        if ended and shop not in said:
            continue
        amount, before = _price(regular)
        (bills if shop in said else found).append(
            {
                "shop": shop,
                "name": names[shop],
                "every": every,
                "amount": show(amount, currency),
                "currency": currency,
                "before": None if before is None else show(before, currency),
                "last": last.day.isoformat(),
                "next": None if ended else next_day(every, last.day).isoformat(),
            }
        )
        if shop in said and not ended:
            monthly += round(amount * last.home / last.amount * EVERY[every][2])
    first = book.entries.filter(deleted=False).aggregate(first=Min("date"))["first"]
    return {
        "currency": home,
        "monthly": show(monthly, home),
        "bills": sorted(bills, key=_soonest),
        "found": sorted(found, key=_soonest),
        "enough_history": bool(first) and (now - first).days >= 60,
    }


def say(book: Book, data: BillInput) -> None:
    """The person says how often a bill comes, or that it is none. Without `every` it is open."""
    shop = merchant_key(data.shop)
    if not shop:
        raise Problem("Which shop is it?", field="shop")
    if data.every is None:
        book.bills.filter(shop=shop).delete()
        return
    if not book.entries.filter(merchant_key=shop, deleted=False).exists():
        raise Problem(f"There is no payment to {data.shop} yet. Record one first.", field="shop")
    Bill.objects.update_or_create(book=book, shop=shop, defaults={"every": data.every})
