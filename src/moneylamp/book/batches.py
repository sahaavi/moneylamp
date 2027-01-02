"""Many rows in one call, usually a bank statement.

Clear rows are recorded together as one action. Nothing is recorded twice and nothing is lost:
a row is recorded, already there, or waiting under "To check". One unreadable row stops the call.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from django.db import transaction
from django.db.models import Q
from pydantic import Field

from moneylamp.book import ledger, questions
from moneylamp.book.accounts import own_sign, raw_balance
from moneylamp.book.drafts import (
    KINDS,
    Draft,
    EntryInput,
    LineInput,
    OriginalInput,
    Side,
    build,
    merchant_key,
    read_date,
)
from moneylamp.book.entries import SPENDING, describe
from moneylamp.book.inputs import MOST_LINES, Input
from moneylamp.book.ledger import Change
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.matching import Known, Row, day_of, now_final, with_keys
from moneylamp.book.models import Account, Action, Agent, Book, Entry, HeldRow, Posting
from moneylamp.book.money import show, to_minor
from moneylamp.book.setup import today
from moneylamp.book.splits import SplitInput, settled_with, someone_else_paid, tidy_split
from moneylamp.problems import Problem

Why = HeldRow.Why


class RowInput(Input):
    ref: str = Field("", description="Your own number for this row, repeated in the answer")
    date: str | None = Field(
        None, description="YYYY-MM-DD, counted from 'today' in get_overview. Default: today"
    )
    description: str = Field(description="The bank's text as printed, or what was bought")
    merchant: str = Field("", description="A clean shop name, if that text is cryptic")
    amount: str = Field(description="Positive, in the account's currency, as 1450.00")
    kind: str = Field(
        "expense",
        json_schema_extra={"enum": list(KINDS)},
        description="refund: money back. transfer: between the person's own accounts, such as "
        "paying the card",
    )
    category: Reference | None = Field(
        None, description="From get_overview. Leave out to use the remembered one"
    )
    lines: list[LineInput] | None = Field(
        None,
        max_length=MOST_LINES,
        description="Only to split a row over categories. Must add up to amount",
    )
    from_account: Reference | None = Field(None, description="Transfer: the account it came from")
    to_account: Reference | None = Field(None, description="Transfer: the account it went to")
    other_amount: str | None = Field(
        None, description="Transfer: the amount on the other account, if its currency differs"
    )
    home_amount: str | None = Field(
        None, description="Worth in home currency, for an account in another currency"
    )
    original: OriginalInput | None = Field(
        None, description="The foreign price, if the bank shows one"
    )
    note: str = ""
    event: Reference | None = Field(None, description="A trip or project")
    split: SplitInput | None = Field(
        None, description="Shared with a group. {} means equally by everyone in it"
    )
    person: Reference | None = Field(
        None, description="Settling up: a transfer to or from the group, and with whom"
    )
    status: Literal["posted", "pending"] = "posted"
    sure: bool = Field(True, description="false: do not record, ask the person first")
    question: str = Field("", description="What to ask, when not sure")
    if_duplicate: Literal["ask", "keep", "skip"] = Field(
        "ask", description="The person's answer: keep both, or skip this one"
    )


class RowChanges(Input):
    """What a person may correct before a waiting row is recorded."""

    date: str | None = None
    merchant: str | None = None
    amount: str | None = None
    kind: str | None = None
    category: Reference | None = None
    lines: list[LineInput] | None = Field(None, max_length=MOST_LINES)
    from_account: Reference | None = None
    to_account: Reference | None = None
    other_amount: str | None = None
    home_amount: str | None = None
    note: str | None = None
    event: Reference | None = None
    split: SplitInput | None = None
    person: Reference | None = None
    account: Reference | None = None


class StatementInput(Input):
    name: str = Field("", description="File name")
    since: str | None = Field(None, alias="from", description="First day, YYYY-MM-DD")
    until: str | None = Field(None, alias="to", description="Last day")
    opening: str | None = Field(
        None, description="Balance before the first row. For a card: what is owed, positive"
    )
    closing: str | None = Field(None, description="Balance after the last row, same sign")


class BatchInput(Input):
    account: Reference | None = Field(None, description="The account these rows are from, by name")
    rows: list[RowInput] = Field(min_length=1, max_length=500)
    statement: StatementInput | None = None
    mode: Literal["record", "preview"] = "record"


@dataclass(frozen=True)
class Doubt:
    """Why a person should look at a row first, and the entry it may be."""

    why: HeldRow.Why
    ask: str
    match: Posting | None = None


@dataclass
class Sorted:
    """Where each row goes."""

    clear: list[Row] = field(default_factory=list)
    known: list[tuple[Row, Posting | None]] = field(default_factory=list)
    skipped: list[tuple[Row, Doubt]] = field(default_factory=list)
    held: list[tuple[Row, Doubt]] = field(default_factory=list)
    # Rows that answer the question which account a shared payment was on.
    shared: list[tuple[Row, HeldRow]] = field(default_factory=list)


def _with_other_account(row: RowInput, account: Account, lookup: Lookup) -> RowInput:
    """A move may name both its accounts. The row keeps only the one that is not its own."""
    if row.from_account is None or row.to_account is None:
        return row
    for name in ("from_account", "to_account"):
        if lookup.account(getattr(row, name), name) == account:
            return row.model_copy(update={name: None})
    raise Problem(
        f"This move is not on {account.name}. Send it in a call of its own, "
        "with one of its two accounts as 'account'.",
        field="from_account",
    )


def _entry_input(row: RowInput, account: Account, lookup: Lookup) -> EntryInput:
    """A statement row speaks from its own account. A move may start or end there."""
    given = row.model_dump(include={"date", "kind", "merchant", "note", "home_amount"})
    given |= {
        name: getattr(row, name) for name in ("lines", "original", "event", "split", "person")
    }
    if "category" in row.model_fields_set:
        given["category"] = row.category
    for name in ("from_account", "to_account"):
        if row.kind == "transfer" and not row.other_amount and getattr(row, name) is not None:
            other = lookup.account(getattr(row, name), name)
            if other.currency != account.currency:
                message = f"What was the amount on {other.name}, in {other.currency}?"
                raise Problem(message, field="other_amount")
    if account.kind == Account.Kind.GROUP and row.split:
        return EntryInput(**given, amount=row.amount)
    if row.from_account is None:
        given |= {"account": account.pk, "amount": row.amount, "to_amount": row.other_amount}
        return EntryInput(**given, to_account=row.to_account)
    given |= {"account": row.from_account, "amount": row.other_amount or row.amount}
    return EntryInput(**given, to_account=account.pk, to_amount=row.amount)


def _tidied(
    row: RowInput, draft: Draft, side: Side, account: Account, lookup: Lookup
) -> dict[str, Any]:
    """Amounts, days and names as the app writes them, for the person who checks the row."""
    # What someone else paid is all of it, not only this person's part.
    others = account.kind == Account.Kind.GROUP
    amount = sum(part.amount for part in draft.shares) if others else side.amount
    tidy = {"date": draft.date.isoformat(), "amount": show(abs(amount), side.currency)}
    for name in ("from_account", "to_account"):
        if (reference := getattr(row, name)) is not None:
            tidy[name] = lookup.account(reference).name
    if row.category is not None:
        kind = "income" if draft.kind == Entry.Kind.INCOME else "expense"
        tidy["category"] = lookup.category(row.category, kind).name
    if row.other_amount is not None:
        other = next(one for one in draft.sides if one.account not in (None, side.account))
        tidy["other_amount"] = show(abs(other.amount), other.currency)
    if draft.kind == Entry.Kind.TRANSFER and draft.group_id is not None:
        # Also when it was left out, because there is only one other person.
        tidy["person"] = settled_with(draft.shares, draft.paid_by_id, lookup)
    if row.split is not None:
        tidy["split"] = tidy_split(draft.shares, draft.group_id, draft.paid_by_id, lookup)
    return tidy


def _read_row(row: RowInput, ref: str, account: Account | None, lookup: Lookup) -> Row:
    account = (someone_else_paid(row.split, lookup) if row.split else None) or account
    if account is None:
        raise Problem("From which account?", field="account")
    if row.kind != "transfer" and row.from_account is not None:
        raise Problem("Only a transfer comes from another account.", field="from_account")
    row = _with_other_account(row, account, lookup)
    draft = build(_entry_input(row, account, lookup), lookup, bank_text=row.description)
    side = next(side for side in draft.sides if side.account == account.pk)
    # Naming one account or both is the same question, so both ways keep the same row.
    silent = {name for name in ("from_account", "to_account") if getattr(row, name) is None}
    data = row.model_dump(mode="json", exclude_unset=True, by_alias=True, exclude=silent)
    data |= _tidied(row, draft, side, account, lookup)
    return Row(ref=ref, account=account, draft=draft, side=side, data=data)


def _read_rows(
    data: BatchInput, account: Account | None, lookup: Lookup
) -> tuple[list[Row], list[dict]]:
    lookup.load_choices({merchant_key(row.merchant or row.description) for row in data.rows})
    rows, errors = [], []
    for number, row in enumerate(data.rows, 1):
        ref = row.ref or str(number)
        try:
            rows.append(_read_row(row, ref, account, lookup))
        except Problem as problem:
            name = "other_amount" if problem.field == "to_amount" else problem.field
            errors.append({"ref": ref, "field": name, "fix": problem.message})
    return with_keys(rows), errors


def _named(posting: Posting) -> str:
    entry = posting.entry
    name = entry.merchant or entry.bank_text or "an entry"
    return f"{name}, {entry.date}, {show(abs(posting.amount), posting.currency)}"


def _doubts(book: Book, rows: Sequence[Row], known: Known) -> dict[str, Doubt]:
    """The first reason per row why a person should look at it. Clear rows are not in here."""
    asking = [row for row in rows if not row.pending and row.choice != "keep"]
    same = known.closest(asking, known.similar)
    asking = [row for row in asking if row.key not in same]
    spent = known.closest(asking, known.logged_as_spending)
    now = today(book)

    def doubt(row: Row) -> Doubt | None:
        if row.pending:
            return Doubt(Why.PENDING, "This is not final at the bank yet.")
        if match := same.get(row.key):
            return Doubt(Why.DUPLICATE, f"Is this the same as {_named(match)}?", match)
        if match := spent.get(row.key):
            ask = f"Is this the payment you recorded as {_named(match)}?"
            return Doubt(Why.OTHER_SIDE, ask, match)
        if row.draft.date > now:
            ask = f"{row.draft.date} is still to come, today is {now}. Is it right?"
            return Doubt(Why.FUTURE, ask)
        if row.data.get("sure") is False:
            return Doubt(Why.UNSURE, row.data.get("question") or "Is this right?")
        return None

    return {row.key: found for row in rows if (found := doubt(row))}


def _sort(book: Book, rows: Sequence[Row], *, ask_first: bool, decided: bool = False) -> Sorted:
    known, result = Known(book, rows), Sorted()
    result.known = [(row, None) for row in rows if row.key in known.keys]
    rest = [row for row in rows if row.key not in known.keys]
    moves = known.closest([row for row in rest if row.choice != "keep"], known.same_moves)
    result.known += [(row, moves[row.key]) for row in rest if row.key in moves]
    rest = [row for row in rest if row.key not in moves]
    doubts = {} if decided else _doubts(book, rest, known)
    sure = [] if ask_first else [row for row in rest if row.key not in doubts]
    result.shared = questions.answered_by(book, sure, decided=decided)
    result.clear += [row for row, _ in result.shared]
    answered = {row.key for row, _ in result.shared}
    rest = [row for row in rest if row.key not in answered]
    for row in rest:
        doubt = doubts.get(row.key)
        if doubt and doubt.match and row.choice == "skip":
            result.skipped.append((row, doubt))
        elif doubt:
            result.held.append((row, doubt))
        elif ask_first:
            result.held.append((row, Doubt(Why.APPROVE, "May I record this?")))
        elif other := next((one for one in result.clear if row.other_side_of(one)), None):
            both = replace(other, draft=other.draft.with_row_key(row.key, row.account.pk))
            result.clear[result.clear.index(other)] = both
            result.known.append((row, None))
        else:
            result.clear.append(row)
    return result


def _old_pending(book: Book, found: Sorted, statement: StatementInput | None) -> dict[int, str]:
    """A pending row goes when its final row arrives, or when its days are on a statement.

    With the key of its final row, when there is one.
    """
    final = [row for row in (*found.clear, *(row for row, _ in found.known)) if not row.pending]
    accounts = {row.account.pk for row in final}
    waiting = list(
        book.held_rows.filter(why=Why.PENDING, skipped=False, account__in=accounts).order_by("id")
    )
    gone = now_final(waiting, final)
    if statement and statement.since and statement.until:
        listed = (i for i in waiting if statement.since <= day_of(i) <= statement.until)
        gone = dict.fromkeys(listed, "") | gone
    return {item.pk: key for item, key in gone.items()}


def _same_again(
    book: Book, asked: list[HeldRow], before: dict[str, dict], agent: Agent | None
) -> bool:
    """The same connection asks the same. Two connections can have the same name."""
    names = ("row", "why", "ask", "by")
    for row in asked:
        old = before.get(row.row_key)
        if old is None or any(getattr(row, name) != old[name] for name in names):
            return False
    steps = book.actions.filter(kind=Action.Kind.ADD).exclude(agent=agent).exclude(rows_asked=[])
    others = {row["id"] for rows in steps.values_list("rows_asked", flat=True) for row in rows}
    return others.isdisjoint(before[row.row_key]["id"] for row in asked)


def _save(
    book: Book,
    found: Sorted,
    *,
    by: str,
    statement: StatementInput | None = None,
    tidy: bool = True,
    agent: Agent | None = None,
) -> Action | None:
    same = {}
    for row, posting in found.known:
        if posting:
            ledger.claim_row(posting, row.key)
            same[row.key] = posting.entry_id
    final = _old_pending(book, found, statement) if tidy else {}
    known = [row.key for row, _ in found.known]
    decided = [row.key for row in found.clear]
    decided += [row.key for row, _ in (*found.held, *found.skipped)]
    old = Q(pk__in=final) | Q(row_key__in=known, skipped=False) | Q(row_key__in=decided)
    taken = [
        row | {"final": final.get(row["id"], ""), "same_as": same.get(row["row_key"])}
        for row in ledger.take_rows(book.held_rows.filter(old))
    ]
    # Rows that went because of an entry from an earlier step come back with that step too.
    new = {side.row_key for row in found.clear for side in row.draft.sides}
    early = [row for row in taken if row["same_as"] or row["final"] and row["final"] not in new]
    ledger.pass_on(book, early)
    taken = [row | {"final": row["final"] if row["final"] in new else ""} for row in taken]
    asked = [
        HeldRow(
            book=book,
            account=row.account,
            row_key=row.key,
            row=row.data,
            why=doubt.why,
            ask=doubt.ask[:300],
            match=doubt.match.entry if doubt.match else None,
            by=by,
            skipped=skipped,
        )
        for group, skipped in ((found.held, False), (found.skipped, True))
        for row, doubt in group
    ]
    before = {row["row_key"]: row for row in taken}
    # The same call sent twice is no step of its own: its questions stay those of the first.
    if asked and not found.clear and _same_again(book, asked, before, agent):
        for row in asked:
            row.pk = before[row.row_key]["id"]
    HeldRow.objects.bulk_create(asked)
    if not found.clear:
        return None
    changes = [Change(None, row.draft) for row in found.clear]
    about = statement.model_dump(by_alias=True) if statement else None
    action = ledger.commit(book, changes, kind=Action.Kind.ADD, by=by, statement=about)
    ledger.remember_rows(action, taken, [{"id": row.pk, "skipped": row.skipped} for row in asked])
    return action


def _check_statement(
    statement: StatementInput, account: Account | None, rows: Sequence[Row], lookup: Lookup
) -> dict[str, Any]:
    """Do the rows add up to the closing balance, and does the app agree with the bank?"""
    if statement.closing is None or account is None:
        return {}
    closing = to_minor(statement.closing, account.currency, field="statement.closing")
    until = read_date(statement.until, lookup, "statement.to")
    balance = raw_balance(account, until) * own_sign(account)
    answer = {
        "closing": show(closing, account.currency),
        "app_balance": show(balance, account.currency),
        "difference": show(closing - balance, account.currency),
    }
    if statement.opening is not None:
        opening = to_minor(statement.opening, account.currency, field="statement.opening")
        moved = sum(row.side.amount for row in rows if not row.pending and row.account == account)
        missing = closing - opening - moved * own_sign(account)
        answer |= {"adds_up": not missing, "missing": show(missing, account.currency)}
    return answer


@transaction.atomic
def log(
    book: Book, data: BatchInput, *, by: str, ask_first: bool = False, agent: Agent | None = None
) -> dict[str, Any]:
    ledger.lock(book)
    lookup = Lookup(book)
    account = None if data.account is None else lookup.account(data.account)
    rows, errors = _read_rows(data, account, lookup)
    if errors:
        return {"recorded": 0, "errors": errors, "tell": "Nothing was recorded. Fix and resend."}
    found = _sort(book, rows, ask_first=ask_first)
    action = None
    if data.mode == "record":
        action = _save(
            book, found, by=by, statement=data.statement, tidy=not ask_first, agent=agent
        )
    entries = list(action.versions.order_by("id").values_list("entry", flat=True)) if action else []
    answer: dict[str, Any] = {
        "recorded": len(entries),
        "ids": entries,
        "action": action.pk if action else None,
        "already_there": [{"ref": row.ref} for row, _ in found.known],
        "to_check": [
            {"ref": row.ref, "why": doubt.why.value, "ask": doubt.ask} for row, doubt in found.held
        ],
        "matched": [
            {"ref": row.ref, "with": question.ask.rpartition(". ")[0]}
            for row, question in found.shared
        ],
        "without_category": [
            row.ref
            for row in found.clear
            if any(not s.account and not s.category for s in row.draft.sides)
        ],
    }
    if data.mode == "preview":
        answer["would_record"] = len(found.clear)
    if data.statement:
        answer["statement"] = _check_statement(data.statement, account, rows, lookup)
    return answer


def _corrected(row: dict, changes: dict) -> dict:
    """The waiting row with the person's corrections. What depended on an old value goes."""
    changed = {name for name, value in changes.items() if value != row.get(name)}
    drop = set()
    if changed & {"amount", "from_account", "to_account"}:
        drop |= {"home_amount", "other_amount"}
    if changed & {"from_account", "to_account"}:
        drop.add("person")
    if "category" in changed:
        drop.add("lines")
    if "lines" in changed:
        drop.add("category")
    kinds = {row.get("kind", "expense"), changes.get("kind", row.get("kind", "expense"))}
    if len(kinds) > 1 and not kinds <= set(SPENDING):
        drop |= {"category", "lines", "from_account", "to_account", "other_amount"}
        drop |= {"split", "person"}
    return {name: value for name, value in row.items() if name not in drop} | changes


class Answer(Input):
    ids: list[int] = Field(min_length=1, max_length=500)
    answer: Literal["record", "skip", "restore"]
    changes: RowChanges | None = None
    same: int | None = None  # the entry that is this shared payment already


def waiting(book: Book) -> list[dict[str, Any]]:
    """Everything under "To check", newest first."""
    held = list(
        book.held_rows.filter(skipped=False)
        .select_related("account", "match", "shared__group")
        .order_by("-id")
    )
    match = {
        item.pk: questions.similar_entry(book, item) if item.shared_id else item.match
        for item in held
    }
    live = [entry for entry in match.values() if entry and not entry.deleted]
    matches = {entry["id"]: entry for entry in describe(book, live)}
    return [
        {
            "id": item.pk,
            "why": item.why,
            "ask": item.ask,
            "account": item.account.name if item.account else None,
            "currency": (item.account or item.shared.group).currency,
            "row": item.row,
            "match": matches.get(match[item.pk].pk) if match[item.pk] else None,
            "by": item.by,
        }
        for item in held
    ]


@transaction.atomic
def answer_held(book: Book, data: Answer, *, by: str) -> dict[str, Any]:
    """The person decided: record these rows, with changes for a single one, or skip them."""
    ledger.lock(book)
    chosen = book.held_rows.filter(pk__in=data.ids, skipped=data.answer == "restore")
    held = list(chosen.select_related("account").order_by("id"))
    if len(held) != len(set(data.ids)):
        raise Problem("This was answered already.", code="not_found", status=404)
    if data.answer != "record":
        if by_other := next((item.by for item in held if item.shared_id), None):
            message = f"If this is not right, ask {by_other} to change it."
            raise Problem(message, code="recorded_by_other", status=409)
        chosen.update(skipped=data.answer == "skip")
        return {"recorded": 0, "action": None}
    if len(held) > 1 and (data.changes or any(item.shared_id for item in held)):
        raise Problem("Answer one row at a time.", field="changes")
    changes = data.changes.model_dump(exclude_unset=True) if data.changes else {}
    lookup = Lookup(book)
    if held[0].shared_id:
        action = questions.answer(book, held[0], changes, data.same, by=by)
        return {"recorded": 1, "action": action.pk}
    if "account" in changes:
        raise Problem("These rows are from one account. Skip them instead.", field="account")
    rows = [
        _read_row(
            RowInput.model_validate(_corrected(item.row, changes)), "", item.account, lookup
        ).with_key(item.row_key)
        for item in held
    ]
    action = _save(book, _sort(book, rows, ask_first=False, decided=True), by=by)
    recorded = action.versions.count() if action else 0
    return {"recorded": recorded, "action": action.pk if action else None}
