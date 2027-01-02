"""One private book per person: accounts, categories and entries.

Amounts are whole numbers in the smallest unit of their currency. An account that is owed
money or holds money is positive; a card or loan you owe is negative.
"""

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class Book(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    home_currency = models.CharField(max_length=3)
    time_zone = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name


class Account(models.Model):
    class Kind(models.TextChoices):
        CHEQUING = "chequing"
        SAVINGS = "savings"
        CASH = "cash"
        CARD = "card"
        LOAN = "loan"
        INVESTMENT = "investment"
        OTHER = "other"
        # What the others in a group owe the person, or below zero: what the person owes them.
        GROUP = "group"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="accounts")
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12, choices=Kind)
    currency = models.CharField(max_length=3)
    closed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint("book", Lower("name"), name="account_name_once"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_debt(self) -> bool:
        return self.kind in {self.Kind.CARD, self.Kind.LOAN}


class Category(models.Model):
    class Kind(models.TextChoices):
        EXPENSE = "expense"
        INCOME = "income"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=60)
    group = models.CharField(max_length=60)
    kind = models.CharField(max_length=7, choices=Kind)
    hidden = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint("book", Lower("name"), name="category_name_once"),
        ]

    def __str__(self) -> str:
        return self.name


class Rule(models.Model):
    """ "Superstore is Groceries": what to choose when an entry does not say."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="rules")
    when = models.CharField(max_length=120)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["book", "when"], name="one_rule_per_text"),
        ]

    def __str__(self) -> str:
        return self.when


class Budget(models.Model):
    """What may go into a category, from this month on, until a later month says otherwise."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="budgets")
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    month = models.DateField()
    # Empty: no plan from this month on.
    amount = models.BigIntegerField(null=True)
    # What is left, or missing, moves to the next month.
    carry = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["category", "month"], name="one_budget_a_month"),
            models.CheckConstraint(condition=models.Q(month__day=1), name="budget_first_of_month"),
        ]

    def __str__(self) -> str:
        return f"{self.category} {self.month}"


class Bill(models.Model):
    """The person said how often a shop's bill comes, or that it is no bill."""

    NEVER = "never"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="bills")
    shop = models.CharField(max_length=120)
    every = models.CharField(max_length=8)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["book", "shop"], name="one_answer_for_a_shop"),
        ]

    def __str__(self) -> str:
        return f"{self.shop}: {self.every}"


class Event(models.Model):
    """A trip or a project with entries of several categories. Never deleted, only hidden."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="events")
    name = models.CharField(max_length=60)
    starts = models.DateField(null=True)
    ends = models.DateField(null=True)
    budget = models.BigIntegerField(null=True)
    # Usually a trip should not use up the monthly plan.
    in_plan = models.BooleanField(default=False)
    hidden = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint("book", Lower("name"), name="event_name_once"),
        ]

    def __str__(self) -> str:
        return self.name


class Rate(models.Model):
    """What one unit of a currency was worth in the book's home currency on a day.

    Only rates that came on their own. Entries with a given home amount are rates as well."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="rates")
    currency = models.CharField(max_length=3)
    date = models.DateField()
    rate = models.DecimalField(max_digits=20, decimal_places=10)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["book", "currency", "date"], name="one_rate_a_day"),
            models.CheckConstraint(condition=models.Q(rate__gt=0), name="rate_above_zero"),
        ]

    def __str__(self) -> str:
        return f"{self.currency} {self.date}"


class Agent(models.Model):
    """An AI agent the person connected, and what it may do."""

    class Mode(models.TextChoices):
        READ = "read"
        ASK = "ask"
        RECORD = "record"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="agents")
    name = models.CharField(max_length=40)
    mode = models.CharField(max_length=6, choices=Mode, default=Mode.RECORD)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True)
    removed_at = models.DateTimeField(null=True)

    def __str__(self) -> str:
        return self.name


class Group(models.Model):
    """People who split costs. They see what they split, and nothing else of each other."""

    name = models.CharField(max_length=60)
    currency = models.CharField(max_length=3)

    def __str__(self) -> str:
        return self.name


class Member(models.Model):
    """Someone in a group. Without an account it is only a name, until that person joins."""

    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="members")
    name = models.CharField(max_length=60)
    account = models.OneToOneField(Account, on_delete=models.PROTECT, null=True)
    invite = models.OneToOneField("people.Invite", on_delete=models.SET_NULL, null=True)
    # What was split before this entry is part of the starting balance of who joins later.
    first_entry = models.BigIntegerField(default=0)
    left = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint("group", Lower("name"), name="member_name_once"),
        ]

    def __str__(self) -> str:
        return self.name


class Entry(models.Model):
    """One thing that happened. Its money is in the postings, which always add up to zero."""

    class Kind(models.TextChoices):
        EXPENSE = "expense"
        INCOME = "income"
        REFUND = "refund"
        TRANSFER = "transfer"
        OPENING = "opening"
        CORRECTION = "correction"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="entries")
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=Kind)
    merchant = models.CharField(max_length=120, blank=True)
    merchant_key = models.CharField(max_length=120, blank=True)
    bank_text = models.CharField(max_length=300, blank=True)
    note = models.CharField(max_length=500, blank=True)
    original_amount = models.BigIntegerField(null=True)
    original_currency = models.CharField(max_length=3, blank=True)
    event = models.ForeignKey(Event, on_delete=models.PROTECT, null=True, related_name="entries")
    # Shared with a group: who paid it. Who owes what is in the shares.
    group = models.ForeignKey(Group, on_delete=models.PROTECT, null=True, related_name="entries")
    paid_by = models.ForeignKey(Member, on_delete=models.PROTECT, null=True)
    # My part of what someone else in a group recorded. Their entry says how much it is.
    copy_of = models.ForeignKey("self", on_delete=models.CASCADE, null=True, related_name="copies")
    # Only for a correction: what the account showed that day. The amount follows from it.
    stated = models.BigIntegerField(null=True)
    # The day it was where the person lived then. It stays, also when they move to another time zone.
    recorded_on = models.DateField()
    # Only for a correction of an investment: is it the start, because nothing was put in before?
    starts = models.BooleanField(null=True)
    deleted = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["book", "copy_of"], condition=models.Q(deleted=False), name="one_copy_each"
            ),
        ]
        indexes = [
            models.Index(fields=["book", "-date", "-id"]),
            models.Index(fields=["book", "merchant_key"]),
        ]

    def __str__(self) -> str:
        return f"{self.date} {self.merchant}"


class Posting(models.Model):
    """One side of an entry: money on an account, or money in a category.

    A side with neither is spending without a category, or a starting balance.
    A deleted entry has no postings, so no total can count it by mistake.
    """

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="postings")
    account = models.ForeignKey(
        Account, on_delete=models.PROTECT, null=True, related_name="postings"
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, null=True, related_name="postings"
    )
    amount = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    home_amount = models.BigIntegerField()
    # The home amount was given, not calculated, so it says what the currency was worth that day.
    sets_rate = models.BooleanField(default=False)
    # Recognises the same statement row when it is sent again. It is made from the account's id
    # too, so two books can never hold the same key.
    row_key = models.CharField(max_length=64, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(account=None) | models.Q(category=None),
                name="account_or_category",
            ),
            models.UniqueConstraint(
                fields=["row_key"], condition=~models.Q(row_key=""), name="statement_row_once"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"


class Share(models.Model):
    """What one member owes of a shared entry. Below zero for a refund.

    The shares of an entry add up to its total. A deleted entry has none.
    """

    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="shares")
    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name="shares")
    # Splits the new total in the same way when the amount is corrected.
    weight = models.BigIntegerField()
    amount = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["entry", "member"], name="one_share_each"),
        ]

    def __str__(self) -> str:
        return f"{self.member_id} owes {self.amount}"


class Action(models.Model):
    """Something a person or agent did, as one step that can be undone."""

    class Kind(models.TextChoices):
        ADD = "add"
        EDIT = "edit"
        DELETE = "delete"
        UNDO = "undo"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="actions")
    kind = models.CharField(max_length=6, choices=Kind)
    by = models.CharField(max_length=80)
    agent = models.ForeignKey(Agent, on_delete=models.SET_NULL, null=True)
    at = models.DateTimeField(auto_now_add=True)
    # The statement it came from: name, first and last day, opening and closing balance.
    statement = models.JSONField(default=dict)
    request_id = models.CharField(max_length=64, blank=True)
    request_hash = models.CharField(max_length=64, blank=True)
    undone_by = models.OneToOneField(
        "self", on_delete=models.SET_NULL, null=True, related_name="undoes"
    )
    # The rows it took away from "To check", whole, and what it left there. `ledger.undo()` needs it.
    rows_taken = models.JSONField(default=list)
    rows_asked = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["book", "request_id"],
                condition=~models.Q(request_id=""),
                name="request_once",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} by {self.by}"


class Version(models.Model):
    """What one action changed in one entry. Null means the entry did not exist."""

    action = models.ForeignKey(Action, on_delete=models.CASCADE, related_name="versions")
    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="versions")
    before = models.JSONField(null=True)
    after = models.JSONField(null=True)

    def __str__(self) -> str:
        return f"{self.entry_id} in {self.action_id}"


class HeldRow(models.Model):
    """A row that was not recorded, because a person has to look at it first."""

    class Why(models.TextChoices):
        DUPLICATE = "duplicate"
        OTHER_SIDE = "other_side"
        UNSURE = "unsure"
        PENDING = "pending"
        FUTURE = "future"
        APPROVE = "approve"
        ACCOUNT = "account"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="held_rows")
    # Empty when the question is which account it was.
    account = models.ForeignKey(Account, on_delete=models.CASCADE, null=True)
    row_key = models.CharField(max_length=64)
    row = models.JSONField()
    why = models.CharField(max_length=12, choices=Why)
    ask = models.CharField(max_length=300)
    match = models.ForeignKey(Entry, on_delete=models.SET_NULL, null=True)
    # The entry of another member that this is about. It is theirs, so never show it from here.
    shared = models.ForeignKey(Entry, on_delete=models.CASCADE, null=True, related_name="asked")
    by = models.CharField(max_length=80)
    at = models.DateTimeField(auto_now_add=True)
    # A skipped row stays known, so the same statement does not ask again.
    skipped = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["book", "row_key"], name="held_row_once"),
        ]

    def __str__(self) -> str:
        return f"{self.why} {self.row_key[:8]}"
