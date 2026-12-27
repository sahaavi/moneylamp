from decimal import Decimal

import pytest

from moneylamp.book.money import allocate, convert, show, to_minor
from moneylamp.problems import Problem


@pytest.mark.parametrize(
    ("text", "currency", "minor"),
    [
        ("4.50", "CAD", 450),
        ("1,450.00", "CAD", 145000),
        ("$12", "USD", 1200),
        ("€ 9.99", "EUR", 999),
        ("1200", "JPY", 1200),
        ("1.234", "KWD", 1234),
        ("0.10", "CAD", 10),
    ],
)
def test_reads_amounts_exactly(text, currency, minor):
    assert to_minor(text, currency) == minor


@pytest.mark.parametrize("text", ["", "abc", "1.234", "NaN", "1e5", "5.000", "9" * 20, "1.2.3"])
def test_refuses_unclear_amounts(text):
    with pytest.raises(Problem) as caught:
        to_minor(text, "CAD", field="amount")
    assert caught.value.field == "amount"


def test_shows_amounts_with_the_right_decimals():
    assert [show(-450, "CAD"), show(5, "CAD"), show(1200, "JPY"), show(1234, "KWD")] == [
        "-4.50",
        "0.05",
        "1200",
        "1.234",
    ]


def test_converts_between_currencies_with_different_decimals():
    assert convert(12000, "USD", "CAD", Decimal("1.39")) == 16680
    assert convert(1000, "JPY", "CAD", Decimal("0.0091")) == 910
    assert convert(-1, "CAD", "JPY", Decimal("50")) == -1  # half a yen rounds away from zero


def test_splitting_never_loses_a_cent():
    assert allocate(1000, [1, 1, 1]) == [334, 333, 333]
    assert allocate(-1000, [1, 1, 1]) == [-334, -333, -333]
    assert allocate(5, [50, 50]) == [3, 2]
    assert sum(allocate(180001, [3, 2, 7])) == 180001


@pytest.mark.parametrize(
    ("text", "currency", "minor"),
    [
        ("18,75", "EUR", 1875),
        ("4,5", "EUR", 450),
        ("1.450,00", "EUR", 145000),
        ("1.234.567", "JPY", 1234567),
        ("1.234,567", "KWD", 1234567),
        ("1 450,00 €", "EUR", 145000),
        ("1’450.00", "CHF", 145000),
        ("1,450", "EUR", 145000),
        ("-3,20", "EUR", -320),
        ("1,23,456.50", "INR", 12345650),
    ],
)
def test_amounts_the_way_other_countries_write_them(text, currency, minor):
    assert to_minor(text, currency) == minor


@pytest.mark.parametrize("text", ["1.450", "1,45,00", "1.45,00", "18,,75", ",75", "1,450,0"])
def test_an_amount_that_could_be_two_things_is_refused(text):
    with pytest.raises(Problem):
        to_minor(text, "EUR")


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("text", "worth"), [("1,4", "140.00"), ("0,714", "71.40"), ("1.4", "140.00")]
)
def test_a_rate_may_have_a_comma(api, text, worth):
    api.post("accounts", {"name": "US", "currency": "USD", "balance": "100", "rate": text})
    assert api.get("accounts")["accounts"][0]["home_balance"] == worth


@pytest.mark.django_db
@pytest.mark.parametrize("text", ["15,800", "one", "NaN", "1,4,2"])
def test_an_unclear_rate_is_asked_again(api, text):
    data = {"name": "US", "currency": "USD", "balance": "100", "rate": text}
    assert api.post("accounts", data, status=400)["field"] == "rate"
