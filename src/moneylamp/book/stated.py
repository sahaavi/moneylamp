"""What an account showed on a day, as its owner or a statement said it.

That stays true when something from before it is recorded later: a deposit that was already in the
value of an investment, or a purchase that the bank had counted. Then the starting balance or the
correction gets another amount, and the balance on that day stays as it was given.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from django.db.models import Min, Q, Sum

from moneylamp.book.drafts import Draft
from moneylamp.book.lookup import Lookup
from moneylamp.book.models import Book, Entry, Posting
from moneylamp.book.money import convert
from moneylamp.book.setup import local_day


def _before(entry: Entry, book: Book) -> Q:
    """What the balance includes: what is older, and for a past day all that happened on it.

    A balance that was given on the same day says nothing about what is recorded after it.
    A starting balance is that of the morning.
    """
    same_day = Q(entry__date=entry.date, entry__lt=entry)
    if entry.kind == Entry.Kind.CORRECTION and entry.date < local_day(book, entry.given_at):
        same_day |= Q(entry__date=entry.date, entry__stated=None)
    return Q(entry__date__lt=entry.date) | same_day


def _work_out(entry: Entry, own: Posting, lookup: Lookup) -> None:
    there = Posting.objects.filter(_before(entry, lookup.book), account=own.account_id)
    amount = entry.stated - (there.aggregate(total=Sum("amount"))["total"] or 0)
    if amount == own.amount:
        return
    if rate := lookup.rate(own.currency, entry.date):
        home = convert(amount, own.currency, lookup.book.home_currency, rate)
    else:  # the entry that said what the currency was worth is gone
        home = amount * own.home_amount // own.amount if own.amount else 0
    entry.postings.filter(pk=own.pk).update(amount=amount, home_amount=home)
    entry.postings.exclude(pk=own.pk).update(amount=-amount, home_amount=-home)


def keep(book: Book, changed: Iterable[Draft]) -> None:
    """Work out again what comes after something that changed."""
    days: dict[int, list[date]] = defaultdict(list)
    for draft in changed:
        for side in draft.sides:
            if side.account:
                days[side.account].append(draft.date)
    given = Posting.objects.filter(entry__stated__isnull=False, account__in=days)
    given = given.annotate(given_at=Min("entry__versions__action__at")).select_related("entry")
    lookup, done = None, set()
    for own in given.order_by("entry__date", "entry"):
        entry, when = own.entry, days[own.account_id]
        if entry.date < min(when) or own.account_id in done:
            continue
        lookup = lookup or Lookup(book)
        entry.given_at = own.given_at
        _work_out(entry, own, lookup)
        if entry.date > max(when):
            done.add(own.account_id)  # this one took up the difference, so later ones stay right
