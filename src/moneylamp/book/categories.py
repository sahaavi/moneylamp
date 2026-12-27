"""Categories, and rules such as 'Superstore is Groceries'."""

from typing import Any, Literal

from django.db import transaction

from moneylamp.book import ledger
from moneylamp.book.drafts import merchant_key
from moneylamp.book.inputs import Input
from moneylamp.book.lookup import Lookup, Reference
from moneylamp.book.models import Book, Category, Rule
from moneylamp.problems import Problem


class CategoryInput(Input):
    name: str
    group: str = "Other"
    kind: Literal["expense", "income"] = "expense"


class CategoryChange(Input):
    name: str | None = None
    group: str | None = None
    hidden: bool | None = None


class RuleInput(Input):
    when: str
    category: Reference


def as_dict(category: Category) -> dict[str, Any]:
    names = ("id", "name", "group", "kind", "hidden")
    return {name: getattr(category, name) for name in names}


def _check(book: Book, name: str, group: str, but: int | None = None) -> None:
    for value, field in ((name, "name"), (group, "group")):
        if not value or len(value) > 60:
            raise Problem("Use 1 to 60 characters.", field=field)
    if name.lower() == "none":
        raise Problem("Choose another name. 'None' means no category.", field="name")
    if book.categories.filter(name__iexact=name).exclude(pk=but).exists():
        raise Problem(f"You already have a category called {name}.", field="name")


@transaction.atomic
def create_category(book: Book, data: CategoryInput) -> Category:
    ledger.lock(book)
    _check(book, data.name, data.group)
    return Category.objects.create(book=book, **data.model_dump())


@transaction.atomic
def change_category(book: Book, category_id: int, data: CategoryChange) -> Category:
    ledger.lock(book)
    category = book.categories.filter(pk=category_id).first()
    if category is None:
        raise Problem("This category does not exist.", code="not_found", status=404)
    for name, value in data.model_dump(exclude_none=True).items():
        setattr(category, name, value)
    _check(book, category.name, category.group, but=category.pk)
    category.save()
    return category


def remember(book: Book, key: str, category_id: int) -> Rule:
    rule, _ = Rule.objects.update_or_create(
        book=book, when=key, defaults={"category_id": category_id}
    )
    return rule


@transaction.atomic
def create_rule(book: Book, data: RuleInput) -> Rule:
    key = merchant_key(data.when)
    if not key:
        raise Problem("Type a word from the shop's name.", field="when")
    lookup = Lookup(book)
    kind = lookup.find_category(data.category).kind
    return remember(book, key, lookup.category(data.category, kind).pk)


def delete_rule(book: Book, rule_id: int) -> None:
    deleted, _ = book.rules.filter(pk=rule_id).delete()
    if not deleted:
        raise Problem("This rule does not exist.", code="not_found", status=404)


def list_rules(book: Book) -> list[dict[str, Any]]:
    rules = book.rules.select_related("category").order_by("when")
    return [{"id": rule.pk, "when": rule.when, "category": rule.category.name} for rule in rules]
