"""Exact money. Amounts are whole numbers of the currency's smallest unit, never floats."""

import re
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from moneylamp.book.currencies import DECIMALS
from moneylamp.problems import Problem

MAX_MINOR = 10**15
# 1450.00 or 1,450.00, and 1,23,456.00 as in India.
_AMOUNT = re.compile(r"-?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d+)?")
# 18,75 or 1.450,00, as in much of Europe.
_COMMA_AMOUNT = re.compile(r"-?(?:\d+,\d{1,2}|\d{1,3}(?:\.\d{3})+,\d+|\d{1,3}(?:\.\d{3}){2,})")
_TWO_MEANINGS = re.compile(r"-?\d{1,3}\.\d{3}")


def check_currency(code: str, *, field: str = "currency") -> str:
    code = code.strip().upper()
    if code not in DECIMALS:
        raise Problem(f"Unknown currency {code!r}. Use a code such as CAD or EUR.", field=field)
    return code


def to_minor(text: str, currency: str, *, field: str = "amount") -> int:
    """'1,450.00' in CAD becomes 145000, and so does '1.450,00'."""
    cleaned = re.sub(r"[\s$€£¥'’]", "", str(text))
    if _COMMA_AMOUNT.fullmatch(cleaned):
        cleaned = cleaned.replace(".", "").replace(",", ".")
    if not _AMOUNT.fullmatch(cleaned):
        raise Problem(f"{text!r} is not an amount. Use a number such as 1450.00.", field=field)
    if DECIMALS[currency] != 3 and _TWO_MEANINGS.fullmatch(cleaned):
        wanted = f"Write it with {DECIMALS[currency]} decimals."
        raise Problem(f"{text!r} can mean two amounts. {wanted}", field=field)
    minor = Decimal(cleaned.replace(",", "")).scaleb(DECIMALS[currency])
    if minor != minor.to_integral_value():
        raise Problem(f"{currency} has {DECIMALS[currency]} decimals. Got {text!r}.", field=field)
    if abs(minor) > MAX_MINOR:
        raise Problem("This amount is too large.", field=field)
    return int(minor)


def show(minor: int, currency: str) -> str:
    return f"{Decimal(minor).scaleb(-DECIMALS[currency]):f}"


def convert(minor: int, source: str, target: str, rate: Decimal) -> int:
    value = Decimal(minor).scaleb(DECIMALS[target] - DECIMALS[source]) * rate
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def allocate(total: int, weights: Sequence[int]) -> list[int]:
    """Split a total by weights. Left-over cents go to the largest remainders, first ones first."""
    whole = sum(weights)
    sign = -1 if total < 0 else 1
    shares = [divmod(abs(total) * weight, whole) for weight in weights]
    left = abs(total) - sum(share for share, _ in shares)
    order = sorted(range(len(weights)), key=lambda index: -shares[index][1])
    extra = set(order[:left])
    return [sign * (share + (index in extra)) for index, (share, _) in enumerate(shares)]
