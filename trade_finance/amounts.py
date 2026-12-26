"""Exact amounts shared by the calculation tools."""

import re
from decimal import Decimal
from fractions import Fraction

_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _visible(text):
    """Refuse control and direction marks, which can disguise a name or an amount on screen."""
    if not text.replace("\u00a0", " ").replace("\u202f", " ").isprintable():
        raise ValueError("hidden characters in text")
    return text


def _amount(key, value):
    if value is None:
        return None
    if isinstance(value, str):
        if not re.fullmatch(r"(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,6})?", value):
            raise ValueError(f"invalid amount for {key}")
        value = Decimal(value)
    elif type(value) is float:
        value = Decimal(str(value))
    elif type(value) is int:
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value < 10**18:
        raise ValueError(f"invalid amount for {key}")
    if value == 0:
        return Fraction(0)
    if value.as_tuple().exponent < -6:
        raise ValueError(f"more than six decimal places for {key}")
    return Fraction(value)


def _format(value, places):
    """Round once, ties to even. Never convert exact ratios to binary floats."""
    scaled = round(value * 10**places)
    whole, part = divmod(abs(scaled), 10**places)
    sign = "-" if scaled < 0 else ""
    return f"{sign}{whole}.{part:0{places}d}"
