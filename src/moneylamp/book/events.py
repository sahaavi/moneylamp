"""Trips and projects: entries of several categories that belong together."""

from datetime import date
from typing import Any

from django.db import transaction
from django.db.models import Count, Q, Sum
from pydantic import Field

from moneylamp.book import ledger
from moneylamp.book.drafts import read_amount
from moneylamp.book.entries import SPENDING
from moneylamp.book.inputs import Input
from moneylamp.book.models import Book, Event
from moneylamp.book.money import show
from moneylamp.problems import Problem


class EventInput(Input):
    name: str
    starts: str | None = Field(None, alias="from", description="YYYY-MM-DD")
    ends: str | None = Field(None, alias="to")
    budget: str | None = Field(None, description="For the whole event, in home currency")
    in_plan: bool = Field(False, description="true: it also counts in the monthly plan")


class EventChange(EventInput):
    name: str | None = None
    hidden: bool = False


def _read_day(text: str | None, field: str) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        raise Problem(f"{text!r} is not a date. Use YYYY-MM-DD.", field=field) from None


def _save(event: Event, data: EventInput) -> Event:
    """Only what was sent changes."""
    ledger.lock(event.book)
    given = data.model_fields_set
    if "name" in given:
        event.name = (data.name or "").strip()
    if "starts" in given:
        event.starts = _read_day(data.starts, "from")
    if "ends" in given:
        event.ends = _read_day(data.ends, "to")
    if "budget" in given:
        home = event.book.home_currency
        event.budget = read_amount(data.budget, home, "budget") if data.budget else None
    for name in {"in_plan", "hidden"} & given:
        setattr(event, name, getattr(data, name))
    if not 0 < len(event.name) <= 60:
        raise Problem("Use 1 to 60 characters.", field="name")
    if event.book.events.filter(name__iexact=event.name).exclude(pk=event.pk).exists():
        raise Problem(f"You already have an event called {event.name}.", field="name")
    if event.starts and event.ends and event.starts > event.ends:
        raise Problem("The first day is after the last day.", field="from")
    event.save()
    return event


@transaction.atomic
def create_event(book: Book, data: EventInput) -> Event:
    return _save(Event(book=book), data)


@transaction.atomic
def change_event(book: Book, event_id: int, data: EventChange) -> Event:
    event = book.events.select_related("book").filter(pk=event_id).first()
    if event is None:
        raise Problem("This event does not exist.", code="not_found", status=404)
    return _save(event, data)


def list_events(book: Book, only: int | None = None) -> list[dict[str, Any]]:
    """Newest first."""
    home = book.home_currency
    spending = Q(entries__kind__in=SPENDING, entries__postings__account=None)
    events = book.events.annotate(
        spent=Sum("entries__postings__home_amount", filter=spending),
        count=Count("entries", filter=Q(entries__deleted=False), distinct=True),
    ).order_by("hidden", "-starts", "-pk")
    rows = []
    for event in events.filter(pk=only) if only else events:
        spent = event.spent or 0
        left = None if event.budget is None else show(event.budget - spent, home)
        rows.append(
            {
                "id": event.pk,
                "name": event.name,
                "from": event.starts,
                "to": event.ends,
                "budget": None if event.budget is None else show(event.budget, home),
                "spent": show(spent, home),
                "left": left,
                "entries": event.count,
                "in_plan": event.in_plan,
                "hidden": event.hidden,
            }
        )
    return rows
