"""Starting a book: home currency, time zone and a ready set of categories."""

from datetime import date, datetime
from zoneinfo import ZoneInfo, available_timezones

from django.db import transaction
from django.utils import timezone

from moneylamp.book.models import Book, Category
from moneylamp.book.money import check_currency
from moneylamp.people.models import User
from moneylamp.problems import Problem

STARTER_CATEGORIES = {
    ("expense", "Home"): (
        "Rent or mortgage",
        "Utilities",
        "Phone and internet",
        "Things for the home",
    ),
    ("expense", "Food"): ("Groceries", "Eating out"),
    ("expense", "Getting around"): ("Transport", "Car"),
    ("expense", "Life"): ("Health", "Clothes", "Fun", "Subscriptions", "Travel", "Gifts"),
    ("expense", "Money"): ("Insurance", "Fees and interest", "Taxes"),
    ("expense", "Other"): ("Other",),
    ("income", "Income"): ("Salary", "Interest and dividends", "Other income"),
}


def local_day(book: Book, at: datetime) -> date:
    """The day it was where the person lives, not where the server runs."""
    return at.astimezone(ZoneInfo(book.time_zone)).date()


def today(book: Book) -> date:
    return local_day(book, timezone.now())


def _check(name: str, home_currency: str, time_zone: str) -> dict[str, str]:
    name = name.strip()
    if not name:
        raise Problem("Enter your name.", field="name")
    if len(name) > 80:
        raise Problem("Use up to 80 characters.", field="name")
    if time_zone not in available_timezones():
        raise Problem("Choose a time zone from the list.", field="time_zone")
    currency = check_currency(home_currency, field="home_currency")
    return {"name": name, "home_currency": currency, "time_zone": time_zone}


def currency_locked(book: Book) -> bool:
    """Amounts already stand in this currency, so it can no longer change."""
    return book.entries.exists() or book.budgets.exists() or book.events.exists()


@transaction.atomic
def change_book(book: Book, *, name: str, home_currency: str, time_zone: str) -> Book:
    values = _check(name, home_currency, time_zone)
    book = Book.objects.select_for_update().get(pk=book.pk)  # as every other write
    if values["home_currency"] != book.home_currency and currency_locked(book):
        message = "The currency can only change while nothing is recorded."
        raise Problem(message, field="home_currency")
    for field, value in values.items():
        setattr(book, field, value)
    book.save()
    return book


@transaction.atomic
def create_book(user: User, *, name: str, home_currency: str, time_zone: str) -> Book:
    values = _check(name, home_currency, time_zone)
    if Book.objects.filter(user=user).exists():
        raise Problem("You are already set up.", code="exists", status=409)
    book = Book.objects.create(user=user, **values)
    Category.objects.bulk_create(
        Category(book=book, name=category, group=group, kind=kind)
        for (kind, group), categories in STARTER_CATEGORIES.items()
        for category in categories
    )
    return book
