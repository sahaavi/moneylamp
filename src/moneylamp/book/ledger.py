"""The only code that writes entries. Every change is one action that can be undone."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

from moneylamp.book import copies, stated
from moneylamp.book.copies import Shared
from moneylamp.book.drafts import Draft, Side, balance_draft
from moneylamp.book.lookup import Lookup
from moneylamp.book.models import (
    Account,
    Action,
    Book,
    Entry,
    HeldRow,
    Member,
    Posting,
    Share,
    Version,
)
from moneylamp.book.setup import today
from moneylamp.book.splits import Part
from moneylamp.problems import Problem

SIDE_FIELDS = (
    "amount",
    "currency",
    "home_amount",
    "account_id",
    "category_id",
    "sets_rate",
    "row_key",
)
ENTRY_FIELDS = tuple(name for name in Draft.__dataclass_fields__ if name not in {"sides", "shares"})
ROW_FIELDS = ("id", "account_id", "row_key", "row", "why", "ask", "match_id", "by", "skipped")


@dataclass(frozen=True)
class Change:
    """A new entry has no `entry`; a deleted entry has no `after`."""

    entry: Entry | None
    after: Draft | None


@dataclass(frozen=True)
class Request:
    """Lets a repeated tap or a retried call find what it already did."""

    id: str = ""
    content: str = ""

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.content.encode()).hexdigest() if self.id else ""


def request_for(request_id: str, content: dict) -> Request:
    return Request(request_id, json.dumps(content, sort_keys=True, default=str))


TWICE = {"statement_row_once": "statement row", "one_copy_each": "shared entry"}


def lock(*own: Book) -> None:
    """One change at a time per book, so two calls cannot both record the same thing.

    What people split changes the books of the whole group, so these wait for each other too.
    Everyone takes the books in the same order, or two could wait for each other for ever.
    """
    groups = Member.objects.filter(account__book__in=own, left=False).values("group")
    together = Member.objects.filter(group__in=groups, left=False).values("account__book")
    books = Book.objects.filter(Q(pk__in=[book.pk for book in own]) | Q(pk__in=together))
    list(books.select_for_update().order_by("pk"))


def earlier(book: Book, request: Request) -> Action | None:
    if not request.id:
        return None
    action = book.actions.filter(request_id=request.id).first()
    if action and action.request_hash != request.digest:
        message = "This request id was used for something else. Use a new one."
        raise Problem(message, code="request_reused", status=409)
    return action


def drafts_of(entries: Sequence[Entry]) -> dict[int, Draft | None]:
    """What the given entries look like now. Deleted ones are None."""
    sides = defaultdict(list)
    rows = Posting.objects.filter(entry__in=entries).order_by("id")
    for entry_id, *values in rows.values_list("entry_id", *SIDE_FIELDS):
        sides[entry_id].append(Side(*values))
    shares = defaultdict(list)
    parts = Share.objects.filter(entry__in=[entry for entry in entries if entry.group_id])
    for entry_id, *values in parts.order_by("id").values_list(
        "entry_id", "member_id", "weight", "amount"
    ):
        shares[entry_id].append(Part(*values))
    return {
        entry.pk: None
        if entry.deleted
        else Draft(
            sides=tuple(sides[entry.pk]),
            shares=tuple(shares[entry.pk]),
            **{name: getattr(entry, name) for name in ENTRY_FIELDS},
        )
        for entry in entries
    }


def _write(book: Book, changes: Sequence[Change]) -> list[Entry]:
    existing = [change.entry for change in changes if change.entry]
    Posting.objects.filter(entry__in=existing).delete()
    Share.objects.filter(entry__in=existing).delete()
    entries = []
    for change in changes:
        entry = change.entry or Entry(book=book, recorded_on=today(book))
        entry.deleted = change.after is None
        for name in ENTRY_FIELDS if change.after else ():
            setattr(entry, name, getattr(change.after, name))
        entries.append(entry)
    Entry.objects.bulk_create([entry for entry in entries if entry.pk is None])
    if existing:
        Entry.objects.bulk_update(existing, ["deleted", *ENTRY_FIELDS])
    Posting.objects.bulk_create(
        Posting(
            entry=entry,
            account_id=side.account,
            category_id=side.category,
            amount=side.amount,
            currency=side.currency,
            home_amount=side.home_amount,
            sets_rate=side.sets_rate,
            row_key=side.row_key,
        )
        for entry, change in zip(entries, changes, strict=True)
        if change.after
        for side in change.after.sides
    )
    Share.objects.bulk_create(
        Share(entry=entry, member_id=part.member, weight=part.weight, amount=part.amount)
        for entry, change in zip(entries, changes, strict=True)
        if change.after
        for part in change.after.shares
    )
    return entries


def shared_with(book: Book, entry_id: int) -> Shared:
    """What the entry of another member means for this person."""
    entry = Entry.objects.select_related("book").get(pk=entry_id)
    if entry.deleted or not entry.group_id:
        message = f"{entry.book.name} has taken this back."
        raise Problem(message, code="not_found", status=404)
    member = Member.objects.select_related("account__book").get(
        account__book=book, group=entry.group_id
    )
    return Shared(entry, drafts_of([entry])[entry.pk], member)


def _check_own_opening(old: Draft) -> None:
    """What was open on the day of joining belongs to the group, like all that came after."""
    if Account.objects.filter(pk=old.sides[0].account, kind=Account.Kind.GROUP).exists():
        message = "This was open when you joined. It changes when the group settles up."
        raise Problem(message, code="recorded_by_other", status=409)


def _own_copies(book: Book, before: dict, changes: Sequence[Change]) -> list[tuple[Shared, bool]]:
    """The person changes their own copy, or says which account it was."""
    found = []
    for change in changes:
        old, new = before.get(change.entry.pk) if change.entry else None, change.after
        if old and old.kind == Entry.Kind.OPENING:
            _check_own_opening(old)
        copy = next((d for d in (new, old) if d and d.copy_of_id), None)
        if copy:
            kept = new if new and new.copy_of_id else None
            shared = shared_with(book, copy.copy_of_id)
            copies.check_own_change(shared, old if old and old.copy_of_id else None, kept)
            found.append((shared, kept is not None))
    return found


def _last_copy(entry: Entry, member: Member) -> tuple[Entry | None, Draft | None, Draft | None]:
    """The member's copy, what it is now, and what it was when it was last there."""
    copy = entry.copies.filter(book=member.account.book).order_by("deleted", "-pk").first()
    if copy is None:
        return None, None, None
    now = drafts_of([copy])[copy.pk]
    version = copy.versions.order_by("-pk").first()
    last = Draft.from_json(version.before) if version and version.before else None
    if last and copies.own_account(last, member):
        last = None
    return copy, now, now or last


def _tell_group(
    book: Book, entries: Sequence[Entry], before: dict, changes: Sequence[Change], kind: Action.Kind
) -> None:
    """Bring the books of the others in line with what this person shared, changed or deleted."""
    theirs: dict[Book, list[Change]] = defaultdict(list)
    openings: dict[int, Member] = {}
    for entry, change in zip(entries, changes, strict=True):
        old, new = before.get(entry.pk), change.after
        if copies.looks_the_same(old, new):
            continue
        gone = not (new and new.shares)
        for member in copies.involved(entry, old, new):
            if entry.pk < member.first_entry:
                openings[member.pk] = member
                continue
            copy, now, last = _last_copy(entry, member)
            shared = Shared(entry, old if gone else new, member)
            own = now and copies.own_account(now, member)
            after = copies.next_copy(shared, now if own else last, gone=gone)
            if shared.needs_account and not gone and not own:
                copies.ask(shared)
            else:
                copies.forget(shared)
            if after != now:
                theirs[member.account.book].append(Change(copy, after))
    for member in openings.values():
        theirs[member.account.book].append(opening(member))
    for other, steps in theirs.items():
        commit(other, steps, kind=kind, by=book.name, from_group=True)


def opening(member: Member) -> Change:
    """What the group owed someone on the day they joined, as one starting balance."""
    entry = Entry.objects.filter(postings__account=member.account, kind=Entry.Kind.OPENING).first()
    amount = copies.balance(member, before=member.first_entry)
    lookup = Lookup(member.account.book)
    day = entry.date if entry else today(member.account.book)
    draft = balance_draft(member.account, amount, day, Entry.Kind.OPENING, lookup)
    return Change(entry, draft)


@transaction.atomic
def commit(
    book: Book,
    changes: Sequence[Change],
    *,
    kind: Action.Kind,
    by: str,
    request: Request | None = None,
    statement: dict | None = None,
    from_group: bool = False,
) -> Action:
    """`from_group`: someone else in the group changed what they shared. All are locked then."""
    if not from_group:
        lock(book)
    request = request or Request()
    before = drafts_of([change.entry for change in changes if change.entry])
    own_copies = [] if from_group else _own_copies(book, before, changes)
    try:
        with transaction.atomic():
            entries = _write(book, changes)
    except IntegrityError as error:
        name = next((name for name in TWICE if name in str(error)), None)
        if name is None:
            raise
        message = f"This would record the same {TWICE[name]} twice."
        raise Problem(message, code="duplicate", status=409) from error
    action = Action.objects.create(
        book=book,
        kind=kind,
        by=by,
        statement=statement or {},
        request_id=request.id,
        request_hash=request.digest,
    )
    Version.objects.bulk_create(
        Version(
            action=action,
            entry=entry,
            before=old.as_json() if (old := before.get(entry.pk)) else None,
            after=change.after.as_json() if change.after else None,
        )
        for entry, change in zip(entries, changes, strict=True)
    )
    drafts = (*before.values(), *(change.after for change in changes))
    stated.keep(book, [draft for draft in drafts if draft])
    for shared, kept in own_copies:
        (copies.forget if kept else copies.ask)(shared)
    if not from_group:
        _tell_group(book, entries, before, changes, kind)
    return action


def claim_row(posting: Posting, key: str) -> None:
    """A recorded entry turned out to be this statement row. Know it when it comes again."""
    Posting.objects.filter(pk=posting.pk, row_key="").update(row_key=key)


def take_rows(rows: QuerySet[HeldRow]) -> list[dict]:
    """Away from "To check". The step keeps them whole, so that undo can put them back."""
    taken = list(rows.order_by("id").values(*ROW_FIELDS))
    rows.delete()
    return taken


def remember_rows(action: Action, taken: Iterable[dict], asked: Iterable[dict]) -> None:
    """Of a row that went, `final` is the key of its final row, `same_as` the entry it was already."""
    names = ("id", "skipped", "final", "same_as")
    action.rows_taken = list(taken)
    action.rows_asked = [{name: row.get(name) for name in names} for row in asked]
    action.save(update_fields=["rows_taken", "rows_asked"])


def pass_on(book: Book, rows: Iterable[dict]) -> None:
    """These rows do not wait because of an entry. Who undoes that entry gets them back."""
    for row in rows:
        keys = [key for key in (row["row_key"], row["final"]) if key]
        added = Version.objects.filter(before__isnull=True, entry__postings__row_key__in=keys)
        for action in book.actions.filter(pk__in=added.values("action")):
            action.rows_taken.append(row | {"same_as": None})
            action.save(update_fields=["rows_taken"])


def _rows_now(book: Book, keys: set[str]) -> tuple[set[str], set[str]]:
    """Which of these statement rows are recorded, and which are under "To check"."""
    there = Posting.objects.filter(entry__book=book, row_key__in=keys)
    waiting = book.held_rows.filter(row_key__in=keys)
    return tuple(set(rows.values_list("row_key", flat=True)) for rows in (there, waiting))


def _draft_at(entry_id: int, action: Action | None = None) -> Draft | None:
    """What the entry was right after this action, or is now. None when it was not there."""
    versions = Version.objects.filter(entry=entry_id).order_by("-pk")
    last = (versions.filter(action__lte=action.pk) if action else versions).first()
    return Draft.from_json(last.after) if last and last.after else None


def _same_money(entry_id: int, action: Action) -> bool:
    """Nobody made it another move since. A new note does not matter."""
    then, now = (
        draft and (draft.kind, draft.date, {(side.account, side.amount) for side in draft.sides})
        for draft in (_draft_at(entry_id, action), _draft_at(entry_id))
    )
    return now is not None and then == now


def _take_back(book: Book, action: Action, asked: dict[int, dict]) -> list[int]:
    """Which rows go: those nobody answered since. One that was an entry before is that again."""
    found = []
    for item in book.held_rows.filter(pk__in=asked):
        skipped, entry = asked[item.pk]["skipped"], asked[item.pk]["same_as"]
        if item.skipped != skipped:
            continue
        if entry and not Posting.objects.filter(row_key=item.row_key).exists():
            same = Posting.objects.filter(entry=entry, account=item.account_id, row_key="")
            if not _same_money(entry, action) or not same.update(row_key=item.row_key):
                continue
        found.append(item.pk)
    return found


def _keys_back(book: Book, changes: Sequence[Change]) -> set[str]:
    """The statement rows that these changes record again."""
    keys = {side.row_key for change in changes if change.after for side in change.after.sides}
    return keys - {""} - _rows_now(book, keys)[0]


def _pairs(book: Book) -> set[tuple[str, str]]:
    """Every pending row that went because of a final row, with that one."""
    steps = book.actions.exclude(rows_taken=[]).values_list("rows_taken", flat=True)
    return {(row["row_key"], row["final"]) for rows in steps for row in rows if row["final"]}


def _check_once(
    book: Book, action: Action, back: set[str], pairs: Iterable[tuple[str, str]]
) -> None:
    """A pending row and its final row are one purchase. Both stay only if both were there."""
    others = {final if pending in back else pending for pending, final in pairs}
    for posting in Posting.objects.filter(entry__book=book, row_key__in=others):
        if _draft_at(posting.entry_id, action) is None:
            message = "This was recorded in another way since, so it would count twice. "
            raise Problem(message + "Delete that entry first.", code="duplicate", status=409)


def _undo_rows(book: Book, action: Action, undone: Action, finals: dict[str, str]) -> None:
    """Take away what the action asked, unless it is answered, and put back what it took away.

    What is recorded does not wait, also when it was recorded in another way since. `finals` are
    the pending rows whose final row is back. One that waits only since the action goes too.
    """
    asked = {row["id"]: row for row in action.rows_asked}
    again = Posting.objects.filter(entry__versions__action=undone).exclude(row_key="")
    old = Q(pk__in=_take_back(book, action, asked))
    old |= Q(row_key__in=again.values("row_key"), skipped=False)
    old |= Q(row_key__in=finals, skipped=False, at__gt=action.at)
    taken = [
        {"final": finals.get(row["row_key"], ""), "same_as": None} | asked.get(row["id"], {}) | row
        for row in take_rows(book.held_rows.filter(old))
    ]
    for row in action.rows_taken:
        if row["same_as"]:
            Posting.objects.filter(entry=row["same_as"], row_key=row["row_key"]).update(row_key="")
    keys = {key for row in action.rows_taken for key in (row["row_key"], row["final"]) if key}
    recorded, waiting = _rows_now(book, keys)
    back, later = {}, []
    # The step can hold two versions of a row. The newest one comes back.
    for row in sorted(action.rows_taken, key=lambda row: row["id"]):
        if not recorded.isdisjoint((row["row_key"], row["final"])):
            later.append(row)
        elif row["row_key"] not in waiting:
            back[row["row_key"]] = row
    HeldRow.objects.bulk_create(
        HeldRow(book=book, **{name: row[name] for name in ROW_FIELDS}) for row in back.values()
    )
    remember_rows(undone, taken, back.values())
    # A question asked in the meantime ends too when its entry is back. It belongs to that step.
    pass_on(book, later + [row for row in taken if row["id"] not in asked])


@transaction.atomic
def undo(book: Book, action_id: int, *, by: str) -> Action:
    """Put back what an action changed. Undoing the same action again does nothing new."""
    lock(book)
    action = book.actions.filter(pk=action_id).first()
    if action is None:
        raise Problem("There is nothing to undo here.", code="not_found", status=404)
    if action.undone_by:
        return action.undone_by
    versions = list(action.versions.select_related("entry").order_by("id"))
    current = drafts_of([version.entry for version in versions])
    old = [side for version in versions if version.before for side in version.before["sides"]]
    in_use = set().union(*_rows_now(book, {side["row_key"] for side in old} - {""}))
    changes = []
    for version in versions:
        now = current[version.entry_id]
        after = Draft.from_json(version.after) if version.after else None
        # An added entry can always go, even after an edit. Other changes must still be there.
        if version.before is None:
            if now:
                changes.append(Change(version.entry, None))
        elif (now and now.as_given()) == (after and after.as_given()):
            before = Draft.from_json(version.before)
            if now:  # A row that waits, or is another entry since, is not this entry's any more.
                own = {side.row_key for side in now.sides}
                before = before.without_row_keys(in_use - own)
            changes.append(Change(version.entry, before.with_row_keys_of(now)))
        else:
            message = "This entry was changed again. Undo the later change first."
            raise Problem(message, code="changed_later", status=409)
    back = _keys_back(book, changes)
    pairs = [pair for pair in _pairs(book) if back.intersection(pair)] if back else []
    _check_once(book, action, back, pairs)
    action.undone_by = commit(book, changes, kind=Action.Kind.UNDO, by=by)
    finals = {pending: final for pending, final in pairs if final in back}
    _undo_rows(book, action, action.undone_by, finals)
    action.save(update_fields=["undone_by"])
    # Undoing an undo brings the first action back, so that one can be undone again.
    book.actions.filter(undone_by=action).update(undone_by=None)
    return action.undone_by
