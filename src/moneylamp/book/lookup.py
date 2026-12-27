"""Turns the names people and agents use into accounts, categories and rates of one book."""

import difflib
import re
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation

from moneylamp.book.currencies import DECIMALS
from moneylamp.book.models import Account, Book, Category, Event, Posting, Rate
from moneylamp.book.money import MAX_MINOR, convert
from moneylamp.problems import Problem

Reference = str | int
LOWEST_RATE, HIGHEST_RATE = Decimal("1e-9"), Decimal("1e9")


def pick(items: Iterable, reference: Reference, *, what: str, field: str):
    """Find by id or by name, whatever the capitals. Suggest the closest name when it fails."""
    items = list(items)
    wanted = str(reference).strip().lower()
    # An account may be called "12", so text is a name first.
    by_name = {} if isinstance(reference, int) else {item.name.lower(): item for item in items}
    if found := by_name.get(wanted) or {str(item.pk): item for item in items}.get(wanted):
        return found
    names = [item.name for item in items]
    close = difflib.get_close_matches(str(reference), names, n=3, cutoff=0.5) or names[:12]
    hint = f"Did you mean {', '.join(close)}?" if close else f"There is no {what} yet."
    raise Problem(f"No {what} is called {reference!r}. {hint}", field=field)


class Lookup:
    """Loads one book once, so a long statement does not ask the database per row.

    An entry that is edited may keep its account, category or people, even when these are gone.
    """

    def __init__(
        self,
        book: Book,
        keep_accounts: Iterable[int] = (),
        keep_categories: Iterable[int] = (),
        keep_members: Iterable[int] = (),
    ):
        self.book = book
        self.keep_members = set(keep_members)
        self._keep_accounts, self._keep_categories = set(keep_accounts), set(keep_categories)
        self.accounts = list(book.accounts.all())
        self.categories = list(book.categories.all())
        self._rules = sorted(
            book.rules.filter(category__hidden=False).values_list("when", "category"),
            key=lambda rule: -len(rule[0]),
        )
        self._last_choice: dict[str, dict[str, int]] = {}
        self._rates = self._load_rates()

    def _load_rates(self) -> dict[str, list[tuple[date, Decimal]]]:
        """Saved rates and rates from entries, by day. What a person typed last wins a day."""
        rates: dict[str, dict[date, Decimal]] = defaultdict(dict)
        for currency, day, rate in self.book.rates.values_list("currency", "date", "rate"):
            rates[currency][day] = rate
        typed = Posting.objects.filter(entry__book=self.book, sets_rate=True)
        for currency, day, amount, home_amount in (
            typed.exclude(currency=self.book.home_currency)
            .order_by("entry__date", "entry_id")
            .values_list("currency", "entry__date", "amount", "home_amount")
        ):
            rates[currency][day] = self._rate_of(amount, currency, home_amount)
        return {currency: sorted(days.items()) for currency, days in rates.items()}

    def _rate_of(self, amount: int, currency: str, home_amount: int) -> Decimal:
        shift = DECIMALS[currency] - DECIMALS[self.book.home_currency]
        return (Decimal(home_amount) / Decimal(amount)).scaleb(shift).copy_abs()

    def find_account(self, reference: Reference, field: str = "account") -> Account:
        return pick(self.accounts, reference, what="account", field=field)

    def find_category(self, reference: Reference, field: str = "category") -> Category:
        return pick(self.categories, reference, what="category", field=field)

    def find_event(self, reference: Reference) -> Event:
        return pick(self.book.events.all(), reference, what="event", field="event")

    def account(self, reference: Reference, field: str = "account") -> Account:
        account = self.find_account(reference, field)
        if account.closed and account.pk not in self._keep_accounts:
            raise Problem(f"{account.name} is closed. Open it again first.", field=field)
        return account

    def category(self, reference: Reference, kind: str, field: str = "category") -> Category:
        category = self.find_category(reference, field)
        if category.hidden and category.pk not in self._keep_categories:
            raise Problem(f"{category.name} is hidden. Show it again first.", field=field)
        if category.kind != kind:
            message = f"{category.name} is for {category.kind}, not for {kind}."
            raise Problem(message, field=field)
        return category

    def load_choices(self, merchant_keys: Iterable[str]) -> None:
        """The category last used for each shop."""
        self._last_choice |= {key: {} for key in merchant_keys}
        used = Posting.objects.filter(
            entry__book=self.book, entry__merchant_key__in=self._last_choice, category__hidden=False
        )
        for key, kind, category in used.order_by("entry__date", "entry_id").values_list(
            "entry__merchant_key", "category__kind", "category"
        ):
            self._last_choice[key][kind] = category

    def guess_category(self, merchant_key: str, kind: str) -> int | None:
        """The longest rule that fits, otherwise what was chosen last time for this shop."""
        if not merchant_key:
            return None
        kinds = {category.pk: category.kind for category in self.categories}
        for when, category in self._rules:
            if f" {when} " in f" {merchant_key} " and kinds[category] == kind:
                return category
        if merchant_key not in self._last_choice:
            self.load_choices([merchant_key])
        return self._last_choice[merchant_key].get(kind)

    def rate(self, currency: str, day: date) -> Decimal | None:
        """The last known rate on that day, or the first one after it."""
        if currency == self.book.home_currency:
            return Decimal(1)
        known = self._rates.get(currency)
        if not known:
            return None
        return known[max(bisect_right(known, day, key=lambda item: item[0]) - 1, 0)][1]

    def to_home(self, amount: int, currency: str, day: date) -> int:
        if not amount:
            return 0
        rate = self.rate(currency, day)
        if rate is None:
            home = self.book.home_currency
            raise Problem(
                f"What was this worth in {home}? Give home_amount once; "
                f"later {currency} entries use the same rate.",
                field="home_amount",
            )
        home_amount = convert(amount, currency, self.book.home_currency, rate)
        if abs(home_amount) > MAX_MINOR:
            raise Problem("This amount is too large.", field="amount")
        return home_amount

    def learn_rate(self, amount: int, currency: str, home_amount: int, day: date) -> None:
        """Later rows of the same statement use the rate that a typed amount shows."""
        if currency != self.book.home_currency:
            self.use_rate(currency, day, self._rate_of(amount, currency, home_amount))

    def use_rate(self, currency: str, day: date, rate: Decimal, field: str = "home_amount") -> None:
        if not LOWEST_RATE < rate < HIGHEST_RATE:
            raise Problem(f"One {currency} cannot be worth that much. Check it.", field=field)
        others = [item for item in self._rates.get(currency, []) if item[0] != day]
        self._rates[currency] = sorted([*others, (day, rate)])

    def save_rate(self, currency: str, day: date, text: str) -> None:
        """A rate that was given on its own, for example with a new account."""
        # 1,4205 as in much of Europe. But 15,800 could be a large rate or a small one.
        has_comma = re.fullmatch(r"0,\d+|\d+,(?!\d{3}$)\d+", text.strip())
        try:
            rate = Decimal(text.replace(",", ".") if has_comma else text)
        except InvalidOperation:
            rate = Decimal("nan")
        if not rate.is_finite():
            raise Problem(f"{text!r} is not a rate. Use for example 1.4205.", field="rate")
        self.use_rate(currency, day, rate, field="rate")
        Rate.objects.update_or_create(
            book=self.book, currency=currency, date=day, defaults={"rate": rate}
        )
