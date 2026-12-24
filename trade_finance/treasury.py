"""Recompute trade working capital from one comparable reporting perimeter."""

import re
from datetime import date
from decimal import Decimal
from fractions import Fraction


_METADATA = ("entity_id", "scope", "period_start", "period_end", "currency", "unit", "source_ids")
_AMOUNTS = (
    "revenue", "cost_of_sales", "purchases",
    "trade_receivables_open", "trade_receivables_close",
    "inventory_open", "inventory_close",
    "trade_payables_open", "trade_payables_close",
)
_OPTIONAL = ("credit_sales", "credit_purchases")
_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _period_days(record):
    dates = []
    for key in ("period_start", "period_end"):
        value = record[key]
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError(f"{key} must be YYYY-MM-DD")
        try:
            dates.append(date.fromisoformat(value))
        except ValueError:
            raise ValueError(f"invalid {key}") from None
    days = (dates[1] - dates[0]).days + 1
    if days <= 0:
        raise ValueError("period_end precedes period_start")
    return days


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


def calculate_working_capital(record: dict) -> dict:
    """Return JSON-ready indicators or raise ValueError on an invalid observation.

    Required amounts can be null. The host resolves source_ids against the registry
    and verifies comparability, origin and cut-off before calling this function.
    """
    if not isinstance(record, dict):
        raise ValueError("working capital record must be an object")
    for field in _METADATA + _AMOUNTS:
        if field not in record:
            raise ValueError(f"missing {field}")
    if record.keys() - set(_METADATA + _AMOUNTS + _OPTIONAL):
        raise ValueError("unexpected working capital field")
    if not isinstance(record["entity_id"], str) or not _ID.fullmatch(record["entity_id"]):
        raise ValueError("invalid entity_id")
    if record["scope"] not in ("consolidated", "standalone"):
        raise ValueError("invalid scope")
    if not isinstance(record["currency"], str) or not re.fullmatch(r"[A-Z]{3}", record["currency"]):
        raise ValueError("invalid currency")
    if record["unit"] not in ("units", "thousands", "millions", "billions"):
        raise ValueError("invalid unit")
    ids = record["source_ids"]
    if not isinstance(ids, list) or not ids or not all(isinstance(s, str) and _ID.fullmatch(s) for s in ids):
        raise ValueError("source_ids must be a non-empty list of valid IDs")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate source_ids")

    days = _period_days(record)
    amounts = {key: _amount(key, record.get(key)) for key in _AMOUNTS + _OPTIONAL}
    for credit, total in (("credit_sales", "revenue"), ("credit_purchases", "purchases")):
        if amounts[credit] is not None and amounts[total] is not None and amounts[credit] > amounts[total]:
            raise ValueError(f"{credit} exceeds {total}")

    proxies, warnings = [], []

    def turnover(metric, balance, flow, fallback=None):
        denominator = fallback if amounts[flow] is None and fallback else flow
        fields = (f"{balance}_open", f"{balance}_close", denominator)
        missing = [key for key in fields if amounts[key] is None]
        if missing:
            warnings.append(f"{metric}: missing {', '.join(missing)}")
            return None
        opening, closing, volume = (amounts[key] for key in fields)
        if volume == 0:
            warnings.append(f"{metric}: zero {denominator}")
            return None
        if denominator != flow:
            proxies.append(f"{metric}: {denominator} used in place of {flow}")
        return (opening + closing) * days / (2 * volume)

    dso = turnover("dso_days", "trade_receivables", "credit_sales", "revenue")
    dio = turnover("dio_days", "inventory", "cost_of_sales")
    dpo = turnover("dpo_days", "trade_payables", "credit_purchases", "purchases")
    ccc = None
    if None not in (dso, dio, dpo):
        ccc = dso + dio - dpo
        if proxies:
            proxies.append("ccc_days: includes proxy inputs")
    else:
        warnings.append("ccc_days: incomplete turnover ratios")

    def working_capital(boundary):
        balances = [amounts[f"{key}_{boundary}"] for key in ("trade_receivables", "inventory", "trade_payables")]
        if None in balances:
            warnings.append(f"{boundary}: incomplete trade working capital balances")
            return None
        receivables, stock, payables = balances
        return receivables + stock - payables

    opening, closing = working_capital("open"), working_capital("close")
    movement = closing - opening if opening is not None and closing is not None else None
    ratios = {"dso_days": dso, "dio_days": dio, "dpo_days": dpo, "ccc_days": ccc}
    return {
        **{key: record[key] for key in _METADATA},
        "period_days": days,
        **{key: _format(value, 2) if value is not None else None for key, value in ratios.items()},
        "opening_trade_working_capital": _format(opening, 6) if opening is not None else None,
        "closing_trade_working_capital": _format(closing, 6) if closing is not None else None,
        "change_trade_working_capital": _format(movement, 6) if movement is not None else None,
        "proxies": proxies,
        "warnings": warnings,
    }
