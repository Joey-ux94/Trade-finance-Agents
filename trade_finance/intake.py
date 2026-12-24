"""Shared bounded JSON input for local and isolated commands."""

import json
import re
from decimal import Decimal

MAX_BYTES = 2_000_000
SEC_BYTES = 32_000_000


def _unique_pairs(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate JSON key")
    return data


def _numeric(token):
    if len(token) > 64:
        raise ValueError("numeric token too long")
    number = Decimal(token)
    if abs(number.as_tuple().exponent) > 100:
        raise ValueError("numeric exponent out of range")
    # Accept integral scores such as 4.0 without losing precision on amounts.
    if -10**18 < number < 10**18 and number == number.to_integral_value():
        return int(number)
    return number


def _invalid_constant(_):
    raise ValueError("non-finite number")


def load_json(raw, limit=MAX_BYTES):
    if len(raw) > limit:
        raise ValueError("JSON byte limit exceeded")
    # Bound object allocation before decoding. Skip escaped characters and
    # punctuation inside quoted text. json.loads remains the syntax authority.
    depth = 0
    quoted = False
    budget = 2_500_000 if limit == SEC_BYTES else 100_000
    for token in re.finditer(rb'\\.|["{}\[\],]', raw):
        mark = token[0]
        if mark == b'"':
            quoted = not quoted
        elif not quoted:
            if mark in (b'{', b'['):
                depth += 1
            elif mark in (b'}', b']'):
                depth -= 1
                continue
            budget -= 1
            if depth > 32 or budget < 0:
                raise ValueError("JSON structure limit exceeded")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                      parse_int=_numeric, parse_float=_numeric, parse_constant=_invalid_constant)
