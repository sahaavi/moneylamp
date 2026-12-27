"""The monthly plan: one amount per category, and what is left of it."""

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q, Sum
from django.db.models.functions import TruncMonth
from pydantic import Field

from moneylamp.book import ledger
from moneylamp.book.entries import SPENDING
from moneylamp.book.inputs import Input
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.models import Book, Budget, Category, Posting
from moneylamp.book.money import show, to_minor
from moneylamp.book.setup import today
from moneylamp.problems import Problem


class PlanInput(Input):
    category: Reference
    amount: str | None = Field(description="Per month, in home currency. null: no plan")
    carry: bool = Field(False, description="Move what is left, or missing, to the next month")
    month: str | None = Field(None, description="From this month on, YYYY-MM. Default: now")
    only_month: bool = Field(False, description="For that one month only")


class PlanStep(Input):
    month: str
    amount: str | None
    carry: bool


class PlanUndo(Input):
    category: Reference
    month: str
    steps: list[PlanStep] = Field(max_length=500)


@dataclass(frozen=True)
class Rule:
    """The plan of one category in one month."""

    amount: int
    carry: bool


def read_month(text: str | None, book: Book) -> date:
    now = today(book).replace(day=1)
    try:
        month = date.fromisoformat(f"{text}-01") if text else now
    except ValueError:
        raise Problem(f"{text!r} is not a month. Use YYYY-MM.", field="month") from None
    if not 1970 <= month.year <= now.year + 10:
        raise Problem(f"{text} is too far in the past or future.", field="month")
    return month


def next_month(month: date) -> date:
    year, index = divmod(month.year * 12 + month.month, 12)
    return date(year, index + 1, 1)


@transaction.atomic
def set_plan(book: Book, data: PlanInput) -> dict[str, Any]:
    """Gives what `restore_plan` needs to take this back."""
    ledger.lock(book)
    month = read_month(data.month, book)
    category = Lookup(book).category(data.category, Category.Kind.EXPENSE)
    amount = None
    if data.amount:
        amount = to_minor(data.amount, book.home_currency)
        if amount < 0:
            raise Problem("The plan cannot be less than zero.", field="amount")
    budgets = book.budgets.filter(category=category)
    steps = [
        {
            "month": f"{budget.month:%Y-%m}",
            "amount": None if budget.amount is None else show(budget.amount, book.home_currency),
            "carry": budget.carry,
        }
        for budget in budgets.filter(month__gte=month).order_by("month")
    ]
    if data.only_month:
        before = budgets.filter(month__lte=month).order_by("month").last()
        values = {"amount": before.amount, "carry": before.carry} if before else {"amount": None}
        budgets.get_or_create(
            month=next_month(month), defaults=values | {"book": book, "category": category}
        )
    else:
        budgets.filter(month__gt=month).delete()
    Budget.objects.update_or_create(
        book=book,
        category=category,
        month=month,
        defaults={"amount": amount, "carry": data.carry},
    )
    return {"category": category.pk, "month": f"{month:%Y-%m}", "steps": steps}


@transaction.atomic
def restore_plan(book: Book, data: PlanUndo) -> None:
    ledger.lock(book)
    category = Lookup(book).category(data.category, Category.Kind.EXPENSE)
    first = read_month(data.month, book)
    book.budgets.filter(category=category, month__gte=first).delete()
    for step in data.steps:
        amount = None if step.amount is None else to_minor(step.amount, book.home_currency)
        Budget.objects.update_or_create(
            book=book,
            category=category,
            month=max(read_month(step.month, book), first),
            defaults={"amount": amount, "carry": step.carry},
        )


def _spent(book: Book, since: date, until: date) -> dict[date, dict[int | None, int]]:
    """Spending per month and category, without the events that have a budget of their own."""
    sides = Posting.objects.filter(
        entry__book=book,
        entry__kind__in=SPENDING,
        entry__date__range=(since, until),
        account=None,
    ).filter(Q(entry__event=None) | Q(entry__event__in_plan=True))
    sums: dict[date, dict[int | None, int]] = defaultdict(dict)
    rows = sides.annotate(month=TruncMonth("entry__date")).values_list("month", "category")
    for month, category, total in rows.annotate(total=Sum("home_amount")):
        sums[month][category] = total
    return sums


def _usual(sums: list[int], months: int) -> int:
    """The same every month, such as rent: exactly that. Otherwise the average, rounded up."""
    if len(sums) == months and len(set(sums)) == 1:
        return sums[0]
    average = max(sum(sums) // months, 0)
    step = 10 ** max(len(str(average)) - 2, 0)
    return -(-average // step) * step


@transaction.atomic
def start_plan(book: Book) -> None:
    """A first plan from what was usually spent in the last three full months."""
    ledger.lock(book)
    month = read_month(None, book)
    since = month
    for _ in range(3):
        since = (since - timedelta(days=1)).replace(day=1)
    spent = _spent(book, since, month - timedelta(days=1))
    if not spent:
        message = "There is no full month to start from yet."
        raise Problem(message, code="nothing_to_do")
    planned = set(book.budgets.values_list("category", flat=True))
    for category in book.categories.filter(kind=Category.Kind.EXPENSE, hidden=False):
        sums = [found[category.pk] for found in spent.values() if category.pk in found]
        amount = _usual(sums, len(spent))
        if amount and category.pk not in planned:
            Budget.objects.create(book=book, category=category, month=month, amount=amount)


def _carried(
    budgets: list[Budget], month: date, spent: dict[date, dict[int | None, int]]
) -> tuple[Rule | None, int]:
    """The rule of this month, and what the months before it left over."""
    changes = {budget.month: budget for budget in budgets}
    now, rule, carried = budgets[0].month, None, 0
    while now <= month:
        if budget := changes.get(now):
            rule = None if budget.amount is None else Rule(budget.amount, budget.carry)
        if rule is None or not rule.carry:
            carried = 0
        if now < month and rule and rule.carry:
            carried += rule.amount - spent[now].get(budgets[0].category_id, 0)
        now = next_month(now)
    return rule, carried


def plan(book: Book, month_text: str | None = None) -> dict[str, Any]:
    month, home = read_month(month_text, book), book.home_currency
    until = min(month.replace(day=monthrange(month.year, month.month)[1]), today(book))
    by_category: dict[Category, list[Budget]] = defaultdict(list)
    budgets = book.budgets.filter(month__lte=month).select_related("category")
    for budget in budgets.order_by("category", "month"):
        by_category[budget.category].append(budget)
    first = min((found[0].month for found in by_category.values()), default=month)
    spent = _spent(book, first, until)
    rows, planned, used, inside = [], 0, 0, set()
    for category, found in by_category.items():
        rule, carried = _carried(found, month, spent)
        if rule is None:
            continue
        inside.add(category.pk)
        gone = spent[month].get(category.pk, 0)
        planned, used = planned + rule.amount + carried, used + gone
        rows.append(
            {
                "category": category.name,
                "amount": show(rule.amount, home),
                "carry": rule.carry,
                "carried": show(carried, home),
                "spent": show(gone, home),
                "left": show(rule.amount + carried - gone, home),
            }
        )
    rows.sort(key=lambda row: -Decimal(row["amount"]))
    names = dict(book.categories.values_list("pk", "name"))
    others = sorted(
        (
            (names.get(key, "No category"), sum_)
            for key, sum_ in spent[month].items()
            if key not in inside
        ),
        key=lambda item: (-item[1], item[0]),
    )
    events = list(
        Posting.objects.filter(
            entry__event__book=book,
            entry__event__in_plan=False,
            entry__kind__in=SPENDING,
            entry__date__range=(month, until),
            account=None,
        )
        .values_list("entry__event__name")
        .annotate(total=Sum("home_amount"))
        .order_by("-total")
    )
    everything = used + sum(total for _, total in others) + sum(total for _, total in events)
    return {
        "month": f"{month:%Y-%m}",
        "currency": home,
        "planned": show(planned, home),
        "spent": show(used, home),
        "left": show(planned - used, home),
        "all_spent": show(everything, home),
        "rows": rows,
        "outside": [{"name": name, "spent": show(total, home)} for name, total in others],
        "events": [{"name": name, "spent": show(total, home)} for name, total in events],
    }
