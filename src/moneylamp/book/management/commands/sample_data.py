"""Half a year of made-up money, to look around in, for screenshots and for trying changes."""

import random
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from moneylamp.book import accounts, bills, entries, events, groups, plan
from moneylamp.book.batches import BatchInput, log
from moneylamp.book.setup import create_book, today
from moneylamp.people.models import Invite, User
from moneylamp.people.services import create_invite

EMAIL, PASSWORD = "robin@example.com", "a made-up password"
AGENT = "Claude"
FRIEND = "sam@example.com"
MONTHS = 6
# What was bought, its category, how often a month, the lowest and the highest price in cents.
SHOPS = (
    ("Greenleaf Market", "Groceries", 5, 3500, 12000),
    ("Oak Street Grocer", "Groceries", 3, 1200, 5500),
    ("Sparrow Coffee Bar", "Eating out", 7, 380, 950),
    ("Luna Kitchen", "Eating out", 2, 2800, 8200),
    ("Transit Compass", "Transport", 2, 2000, 4000),
    ("Ridge Gas", "Car", 2, 4200, 6800),
    ("Tidal Clothing", "Clothes", 1, 3000, 14000),
    ("Harbour Cinema", "Fun", 1, 1500, 4200),
    ("Wellness Pharmacy", "Health", 1, 900, 5200),
)
# On the same day every month: day, what, category, cents, account.
BILLS = (
    (1, "Cityview Property", "Rent or mortgage", 145000, "Chequing"),
    (5, "Brightwave Mobile", "Phone and internet", 5500, "Visa"),
    (7, "Vidstream", "Subscriptions", 1736, "Visa"),
    (12, "North Hydro", "Utilities", 8400, "Chequing"),
    (20, "Fernhill Gym", "Health", 4200, "Visa"),
)


def cents(value: int) -> str:
    return f"{value / 100:.2f}"


class Command(BaseCommand):
    help = f"Fill an empty app with made-up data. Sign in as {EMAIL} with '{PASSWORD}'."

    def add_arguments(self, parser):
        parser.add_argument("--shared", action="store_true", help=f"With a group, and {FRIEND}")

    @transaction.atomic
    def handle(self, *args, **options):
        if User.objects.exists():
            raise CommandError("This app is in use. Sample data only goes into an empty one.")
        user = User.objects.create_user(EMAIL, PASSWORD)
        self.book = create_book(
            user, name="Robin", home_currency="CAD", time_zone="America/Vancouver"
        )
        self.dice, self.now = random.Random(7), today(self.book)
        month = self.now.year * 12 + self.now.month - 1
        months = range(month - MONTHS + 1, month + 1)
        firsts = [date(index // 12, index % 12 + 1, 1) for index in months]
        self._add_accounts(firsts[0] - timedelta(days=1))
        for first in firsts:
            self._add_month(first)
        self._add_values(firsts)
        self._add_trip(firsts[-2])
        for shop in ("Cityview Property", "Brightwave Mobile", "Vidstream"):
            bills.say(self.book, bills.BillInput(shop=shop, every="month"))
        plan.start_plan(self.book)
        self._leave_questions()
        if options["shared"]:
            self._add_group(firsts[-1])
        self.stdout.write(f"Ready at {settings.APP_URL}: {EMAIL}, password '{PASSWORD}'")

    def _add_accounts(self, start: date) -> None:
        for name, kind, balance in (
            ("Chequing", "chequing", "3200"),
            ("Savings", "savings", "8500"),
            ("Visa", "card", "640"),
            ("Index fund", "investment", "12400"),
        ):
            data = {"name": name, "kind": kind, "balance": balance, "as_of": str(start)}
            accounts.create_account(self.book, accounts.AccountInput(**data), by="Robin")

    def _log(self, account: str, rows: list[dict]) -> None:
        past = [row | {"date": str(row["date"])} for row in rows if row["date"] <= self.now]
        if past:
            log(self.book, BatchInput(account=account, rows=past), by=AGENT)

    def _add_month(self, first: date) -> None:
        dice, bought = self.dice, []
        for shop, category, times, low, high in SHOPS:
            for _ in range(times):
                day, price = first.replace(day=dice.randint(1, 28)), dice.randint(low, high)
                bought.append(self._row(day, shop, price, category=category))
        regular = {"Visa": [], "Chequing": []}
        for day, what, category, price, account in BILLS:
            if what == "Vidstream" and first < self.now.replace(day=1):
                price -= 237  # it went up this month
            row = self._row(first.replace(day=day), what, price, category=category)
            regular[account].append(row)
        paid = sum(round(float(row["amount"]) * 100) for row in bought + regular["Visa"])
        pay = {"kind": "income", "category": "Salary"}
        self._log("Visa", bought + regular["Visa"])
        self._log(
            "Chequing",
            regular["Chequing"]
            + [
                self._row(first.replace(day=day), "Acme Tools pay", 214350, **pay)
                for day in (14, 28)
            ]
            + [self._move(first.replace(day=26), paid, "Visa")]
            + [self._move(first.replace(day=15), 40000, "Savings")]
            + [self._move(first.replace(day=16), 30000, "Index fund")],
        )

    def _add_values(self, firsts: list[date]) -> None:
        """What the fund was worth at the end of each month, as its statements say."""
        fund = self.book.accounts.get(name="Index fund")
        for first, value in zip(
            firsts[1:], ("12890", "13020", "13660", "14130", "14720"), strict=True
        ):
            stated = accounts.BalanceInput(balance=value, date=str(first - timedelta(days=1)))
            accounts.set_balance(fund, stated, by=AGENT)

    def _add_trip(self, month: date) -> None:
        """A weekend away in the month before this one, with a budget of its own."""
        first, name = month.replace(day=13), "Weekend in Tofino"
        days = {"from": str(first), "to": str(first + timedelta(days=2))}
        events.create_event(self.book, events.EventInput(name=name, budget="700", **days))
        trip = (
            (0, "Island Ferries", "Travel", 9860),
            (0, "Driftwood Inn", "Travel", 31200),
            (1, "Salt Spoon", "Eating out", 7430),
            (2, "Tidepool Books", "Fun", 2895),
        )
        self._log(
            "Visa",
            [
                self._row(first + timedelta(days=day), what, price, category=category, event=name)
                for day, what, category, price in trip
            ],
        )

    @staticmethod
    def _row(day: date, what: str, price: int, **more) -> dict:
        return {"date": day, "description": what, "merchant": what, "amount": cents(price)} | more

    def _move(self, day: date, price: int, to: str) -> dict:
        return self._row(day, f"Transfer to {to}", price, kind="transfer", to_account=to)

    def _add_group(self, month: date) -> None:
        """Robin shares a flat with Sam, who has joined, and with Mia, who is only a name."""
        sam = create_book(
            User.objects.create_user(FRIEND, PASSWORD),
            name="Sam",
            home_currency="CAD",
            time_zone="America/Vancouver",
        )
        account = accounts.AccountInput(name="Bank", balance="1900", as_of=str(month))
        accounts.create_account(sam, account, by="Sam")
        flat = groups.create_group(self.book, groups.GroupInput(name="Flat", people=["Sam", "Mia"]))
        invite, _ = create_invite(self.book.user)
        groups.invite_person(flat, groups.show_group(flat)["people"][1]["id"], invite)
        Invite.objects.update(used_by=sam.user)
        groups.join(sam)
        rent = self.book.entries.get(merchant="Cityview Property", date=month)
        entries.change(self.book, rent.pk, entries.EntryChange(split={}), by="Robin")

        def add(book, amount, day, merchant, category, **more):
            typed = {"amount": amount, "merchant": merchant, "category": category, "split": {}}
            when = min(month.replace(day=day), self.now)
            entries.record(book, entries.NewEntry(**typed | more, date=str(when)), by=book.name)

        add(sam, "96.30", 2, "Oak Street Grocer", "Groceries", account="Bank")
        add(self.book, "75.00", 3, "Fiber Nord", "Phone and internet", split={"paid_by": "Mia"})
        paid = {"person": "Robin", "account": "Bank", "amount": "400", "date": str(self.now)}
        groups.settle(sam, groups.SettleInput(**paid, direction="i_paid"), by="Sam")

    def _leave_questions(self) -> None:
        """What a real statement leaves: a possible double, an unclear shop and a pending row."""
        rows = [
            self._row(self.now, "SQ *LMN 4471", 3737, sure=False, question="Which shop is this?"),
            self._row(self.now, "Harvest Foods", 2395, category="Groceries", status="pending"),
        ]
        last = self.book.entries.filter(kind="expense", merchant="Greenleaf Market").last()
        price = -last.postings.exclude(account=None).get().amount
        rows.append(self._row(last.date + timedelta(days=1), "GREENLEAF MARKET 118", price))
        self._log("Visa", rows)
