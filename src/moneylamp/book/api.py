from typing import Any

from django.http import HttpRequest, HttpResponse
from ninja import Query, Router

from moneylamp.book import (
    accounts,
    batches,
    bills,
    categories,
    entries,
    events,
    export,
    groups,
    ledger,
    plan,
)
from moneylamp.book.inputs import Input
from moneylamp.book.look import look
from moneylamp.book.models import Action, Book
from moneylamp.book.setup import today
from moneylamp.book.summary import SummaryInput, summary
from moneylamp.book.worth import balances, worth
from moneylamp.problems import Problem

router = Router()


def book_of(request: HttpRequest) -> Book:
    book = Book.objects.filter(user=request.user).first()
    if book is None:
        raise Problem("Finish the set-up first.", code="setup_needed", status=409)
    return book


def _entry_answer(action: Action) -> dict[str, Any]:
    entry = action.versions.select_related("entry").first().entry
    shown = entries.describe(action.book, [entry])[0] if not entry.deleted else {"id": entry.pk}
    return shown | {"action": action.pk}


@router.get("accounts")
def list_accounts(request: HttpRequest):
    return accounts.overview(book_of(request))


@router.post("accounts")
def create_account(request: HttpRequest, data: accounts.AccountInput):
    book = book_of(request)
    return {"id": accounts.create_account(book, data, by=book.name).pk}


@router.patch("accounts/{int:account_id}")
def change_account(request: HttpRequest, account_id: int, data: accounts.AccountChange):
    account = accounts.get_account(book_of(request), account_id)
    return {"id": accounts.change_account(account, data).pk}


@router.get("accounts/{int:account_id}/balances")
def account_balances(request: HttpRequest, account_id: int, days: int = Query(90, ge=2, le=1100)):
    return balances(accounts.get_account(book_of(request), account_id), days)


@router.post("accounts/{int:account_id}/balance")
def set_balance(request: HttpRequest, account_id: int, data: accounts.BalanceInput):
    account = accounts.get_account(book_of(request), account_id)
    return _entry_answer(accounts.set_balance(account, data, by=account.book.name))


@router.get("entries")
def find_entries(request: HttpRequest, filters: Query[entries.Filters]):
    return entries.find(book_of(request), filters)


@router.post("entries")
def record_entry(request: HttpRequest, data: entries.NewEntry):
    book = book_of(request)
    return _entry_answer(entries.record(book, data, by=book.name))


@router.get("entries/{int:entry_id}")
def show_entry(request: HttpRequest, entry_id: int):
    book = book_of(request)
    return entries.describe(book, [entries.get_entry(book, entry_id)])[0]


@router.patch("entries/{int:entry_id}")
def change_entry(request: HttpRequest, entry_id: int, data: entries.EntryChange):
    book = book_of(request)
    answer = _entry_answer(entries.change(book, entry_id, data, by=book.name))
    if data.category:
        key = entries.get_entry(book, entry_id).merchant_key
        rule = book.rules.filter(when=key).select_related("category").first()
        answer["remembered"] = {"when": rule.when, "category": rule.category.name} if rule else None
    return answer


@router.delete("entries/{int:entry_id}")
def delete_entry(request: HttpRequest, entry_id: int):
    book = book_of(request)
    return _entry_answer(entries.remove(book, [entry_id], by=book.name))


@router.get("entries/{int:entry_id}/history")
def entry_history(request: HttpRequest, entry_id: int):
    entry = entries.get_entry(book_of(request), entry_id, deleted=True)
    return {"history": entries.history(entry)}


@router.post("actions/{int:action_id}/undo")
def undo(request: HttpRequest, action_id: int):
    book = book_of(request)
    return {"action": ledger.undo(book, action_id, by=book.name).pk}


@router.get("categories")
def list_categories(request: HttpRequest):
    found = book_of(request).categories.order_by("kind", "id")
    return {"categories": [categories.as_dict(category) for category in found]}


@router.post("categories")
def create_category(request: HttpRequest, data: categories.CategoryInput):
    return categories.as_dict(categories.create_category(book_of(request), data))


@router.patch("categories/{int:category_id}")
def change_category(request: HttpRequest, category_id: int, data: categories.CategoryChange):
    return categories.as_dict(categories.change_category(book_of(request), category_id, data))


@router.get("rules")
def list_rules(request: HttpRequest):
    return {"rules": categories.list_rules(book_of(request))}


@router.post("rules")
def create_rule(request: HttpRequest, data: categories.RuleInput):
    return {"id": categories.create_rule(book_of(request), data).pk}


@router.delete("rules/{int:rule_id}")
def delete_rule(request: HttpRequest, rule_id: int):
    categories.delete_rule(book_of(request), rule_id)
    return {"deleted": True}


@router.get("checks")
def list_checks(request: HttpRequest):
    return {"checks": batches.waiting(book_of(request))}


@router.post("checks/answer")
def answer_checks(request: HttpRequest, data: batches.Answer):
    book = book_of(request)
    return batches.answer_held(book, data, by=book.name)


@router.get("summary")
def show_summary(request: HttpRequest, data: Query[SummaryInput]):
    return summary(book_of(request), data)


@router.get("worth")
def show_worth(request: HttpRequest, months: int = Query(12, ge=1, le=120)):
    return worth(book_of(request), months)


@router.get("plan")
def show_plan(request: HttpRequest, month: str | None = None):
    return plan.plan(book_of(request), month)


@router.put("plan")
def set_plan(request: HttpRequest, data: plan.PlanInput):
    book = book_of(request)
    undo = plan.set_plan(book, data)
    return plan.plan(book, data.month) | {"undo": undo}


@router.post("plan/undo")
def undo_plan(request: HttpRequest, data: plan.PlanUndo):
    book = book_of(request)
    plan.restore_plan(book, data)
    return plan.plan(book, data.month)


@router.post("plan/start")
def start_plan(request: HttpRequest):
    book = book_of(request)
    plan.start_plan(book)
    return plan.plan(book)


@router.get("events")
def list_events(request: HttpRequest):
    return {"events": events.list_events(book_of(request))}


@router.post("events")
def create_event(request: HttpRequest, data: events.EventInput):
    book = book_of(request)
    return events.list_events(book, only=events.create_event(book, data).pk)[0]


@router.patch("events/{int:event_id}")
def change_event(request: HttpRequest, event_id: int, data: events.EventChange):
    book = book_of(request)
    return events.list_events(book, only=events.change_event(book, event_id, data).pk)[0]


class NameInput(Input):
    name: str


@router.get("bills")
def list_bills(request: HttpRequest):
    return bills.list_bills(book_of(request))


@router.put("bills")
def say_bill(request: HttpRequest, data: bills.BillInput):
    bills.say(book_of(request), data)
    return {"shop": data.shop}


@router.get("look")
def show_look(request: HttpRequest, month: str = ""):
    book = book_of(request)
    return look(book, plan.read_month(month or None, book))


@router.get("groups")
def list_groups(request: HttpRequest):
    return {"groups": groups.list_groups(book_of(request))}


@router.post("groups")
def create_group(request: HttpRequest, data: groups.GroupInput):
    return groups.show_group(groups.create_group(book_of(request), data))


@router.get("groups/{int:group_id}")
def show_group(request: HttpRequest, group_id: int, limit: int = Query(50, ge=1, le=5000)):
    account = groups.find_group(book_of(request), group_id)
    return groups.show_group(account) | {
        "entries": groups.shared_entries(account, limit=limit),
        "count": groups.count_entries(account),
    }


@router.patch("groups/{int:group_id}")
def rename_group(request: HttpRequest, group_id: int, data: NameInput):
    account = groups.find_group(book_of(request), group_id)
    groups.rename_group(account, data.name)
    return {"id": account.pk}


@router.post("groups/{int:group_id}/people")
def add_person(request: HttpRequest, group_id: int, data: NameInput):
    return {"id": groups.add_person(groups.find_group(book_of(request), group_id), data.name).pk}


@router.delete("groups/{int:group_id}/people/{int:person_id}")
def remove_person(request: HttpRequest, group_id: int, person_id: int):
    groups.remove_person(groups.find_group(book_of(request), group_id), person_id)
    return {"removed": True}


@router.post("groups/settle")
def settle(request: HttpRequest, data: groups.SettleInput):
    book = book_of(request)
    return _entry_answer(groups.settle(book, data, by=book.name))


@router.get("export.csv")
def download(request: HttpRequest):
    book = book_of(request)
    name = f'attachment; filename="entries-{today(book)}.csv"'
    headers = {"Content-Disposition": name}
    return HttpResponse(
        export.as_csv(book), content_type="text/csv; charset=utf-8", headers=headers
    )
