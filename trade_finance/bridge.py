"""Balance movements and cash flows on one reviewed reporting perimeter."""

from decimal import Decimal
from fractions import Fraction

from .amounts import _amount, _format
from .treasury import calculate_working_capital

_SIGNED = ("operating_cash_flow", "reported_wc_cash_effect")
# Cash uses are positive amounts paid during the period.
_USES = ("capital_expenditure", "acquisitions", "equity_investments", "dividends", "share_buybacks")
_FACTS = (*_SIGNED, "cash_equivalents", "debt_due_one_year", "committed_undrawn", *_USES)
_MATCH = ("entity_id", "scope", "currency", "unit", "period_start", "period_end")


def _signed(field, value):
    negative = (isinstance(value, str) and value.startswith("-")) or (
        type(value) in (int, float, Decimal) and value < 0)
    if negative:
        if field not in _SIGNED:
            raise ValueError("negative balance in decision inputs")
        value = value[1:] if isinstance(value, str) else -value
    amount = _amount(field, value)
    if amount is None:
        raise ValueError("omit unknown facts")
    return -amount if negative else amount


def _facts(base, inputs):
    if inputs is None:
        return {}
    if (not isinstance(inputs, dict) or set(inputs) != {*_MATCH, "facts"}
            or any(inputs[key] != base[key] for key in _MATCH)):
        raise ValueError("decision inputs must match the selected observation")
    facts = inputs["facts"]
    if not isinstance(facts, dict) or not facts or set(facts) - set(_FACTS):
        raise ValueError("invalid decision facts")
    out = {}
    for key, row in facts.items():
        if (not isinstance(row, dict) or set(row) != {"value", "source_id", "page"}
                or row["source_id"] not in base["source_ids"]
                or type(row["page"]) is not int or not 1 <= row["page"] <= 99999):
            raise ValueError("decision fact requires a financial source and PDF page")
        out[key] = {**row, "value": _format(_signed(key, row["value"]), 6)}
    return out


def decision_bridge(working_capital_record, decision_inputs=None):
    """Cash signs are from the company's perspective. The residual is not an adjustment."""
    r = working_capital_record
    base = calculate_working_capital(r)
    facts = _facts(base, decision_inputs)
    changes = {}
    for key in ("trade_receivables", "inventory", "trade_payables"):
        opening, closing = (_amount(key, r[key + suffix]) for suffix in ("_open", "_close"))
        changes[key] = None if None in (opening, closing) else _format(closing - opening, 6)
    movement = base["change_trade_working_capital"]
    implied = None if movement is None else -Fraction(movement)
    reported = facts.get("reported_wc_cash_effect", {}).get("value")
    residual = None if reported is None or implied is None else Fraction(reported) - implied
    return {
        "balances_change": changes, "facts": facts,
        "implied_trade_cash_effect": None if implied is None else _format(implied, 6),
        "unreconciled_difference": None if residual is None else _format(residual, 6),
        "cycle_available": base["ccc_days"] is not None, "proxies": base["proxies"],
        "external_action_authorized": False,
        "notice": "Separate reported cash from changes in trade balances. Reconcile scope and noncash items.",
    }
