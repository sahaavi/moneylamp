import pytest
from django.core.management import CommandError, call_command

from moneylamp.book.batches import waiting
from moneylamp.book.groups import list_groups
from moneylamp.book.models import Book


@pytest.mark.django_db
@pytest.mark.parametrize("day", [(2026, 12, 26), (2027, 3, 1), (2027, 3, 31)])
def test_sample_data_fills_an_empty_app_once(freeze_day, day, capsys):
    freeze_day(*day)
    call_command("sample_data")
    book = Book.objects.get()
    assert book.entries.count() > 150
    assert {row["why"] for row in waiting(book)} >= {"unsure", "pending", "duplicate"}
    with pytest.raises(CommandError, match="in use"):
        call_command("sample_data")


@pytest.mark.django_db
def test_sample_data_with_a_group(freeze_day):
    freeze_day(2026, 12, 26)
    call_command("sample_data", "--shared")
    robin, sam = Book.objects.order_by("pk")
    (flat,), (same,) = list_groups(robin), list_groups(sam)
    balances = {person["name"]: person["balance"] for person in flat["people"]}
    assert balances == {person["name"]: person["balance"] for person in same["people"]}
    assert "account" in {row["why"] for row in waiting(robin)}
