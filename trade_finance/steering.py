"""Portable arithmetic for one audience. No credit decision or eligibility input."""

import re
from datetime import date
from decimal import Decimal
from fractions import Fraction

from .amounts import _amount, _format, _ID

_SCOPE = ("entity_id", "scope", "currency", "unit", "period_start", "period_end", "as_of_date")
_COSTS = ("funding_cost", "operating_cost", "expected_loss")
_AMOUNTS = ("revenue", *_COSTS, "allocated_capital")


def _fields(row, keys):
    if not isinstance(row, dict) or set(row) != set(keys):
        raise ValueError("unexpected or missing planning fields")


def _money(n):
    return _format(n, 6) if n is not None else None


def _required(row, key):
    value = _amount(key, row[key])
    if value is None:
        raise ValueError("missing planning amount")
    return value


def _economics(plan):
    _fields(plan, (*_SCOPE, "horizon_days", "annual_hurdle_pct", "deals"))
    days = plan["horizon_days"]
    hurdle = _required(plan, "annual_hurdle_pct")
    if type(days) is not int or not 1 <= days <= 366 or hurdle > 100:
        raise ValueError("invalid common horizon or hurdle rate")
    deals = plan["deals"]
    if not isinstance(deals, list) or not 1 <= len(deals) <= 100:
        raise ValueError("expected 1 to 100 deals")
    seen, results = set(), []
    for row in deals:
        _fields(row, ("opportunity_id", "flow_id", *_AMOUNTS))
        if not isinstance(row["flow_id"], str) or not _ID.fullmatch(row["flow_id"]):
            raise ValueError("invalid flow reference")
        key = row["opportunity_id"]
        if not isinstance(key, str) or not _ID.fullmatch(key) or key.casefold() in seen:
            raise ValueError("invalid or duplicate opportunity")
        seen.add(key.casefold())
        amounts = {name: _amount(name, row[name]) for name in _AMOUNTS}
        missing = [k for k, v in amounts.items() if v is None]
        capital = amounts["allocated_capital"]
        if capital == 0:
            raise ValueError("average allocated capital must be positive")
        net = charge = profit = annual = minimum = None
        if not missing:
            costs = sum(amounts[k] for k in _COSTS)
            net = amounts["revenue"] - costs
            charge = capital * hurdle * days / 36500
            profit = net - charge
            annual = net * 36500 / (days * capital)
            minimum = costs + charge
        results.append({
            "opportunity_id": key, "missing": missing,
            "net_contribution": _money(net), "capital_charge": _money(charge),
            "break_even_revenue": _money(minimum), "economic_profit": _money(profit),
            "annual_return_pct": _format(annual, 2) if annual is not None else None,
            # Do not present a sub-precision surplus as a positive business case.
            "above_hurdle": None if missing else Fraction(_money(profit)) > 0,
        })
    return {"horizon_days": days, "annual_hurdle_pct": _money(hurdle), "deals": results}


def _flow(value):
    negative = (isinstance(value, str) and value.startswith("-")) or (
        type(value) in (int, float, Decimal) and value < 0)
    if negative:
        value = value[1:] if isinstance(value, str) else abs(value)
    amount = _amount("weekly cash", value)
    if amount is None:
        raise ValueError("missing weekly cash flow")
    return -amount if negative else amount


def _liquidity(plan):
    _fields(plan, (*_SCOPE, "opening_cash", "minimum_cash", "minimum_cash_verified", "spend_excluded",
                   "proposed_spend", "spend_week", "deferred_week", "weekly_net_cash", "stress_weekly_net_cash"))
    if plan["minimum_cash_verified"] is not True or plan["spend_excluded"] is not True:
        raise ValueError("confirm the minimum and exclude the proposed spend from both paths")
    opening, floor, spend = (_required(plan, k) for k in ("opening_cash", "minimum_cash", "proposed_spend"))
    early, late = plan["spend_week"], plan["deferred_week"]
    if not spend or type(early) is not int or type(late) is not int or not 1 <= early < late <= 13:
        raise ValueError("expected a positive outlay and two ordered weeks from 1 to 13")
    paths, balances = {}, []
    for name, field in (("base", "weekly_net_cash"), ("stress", "stress_weekly_net_cash")):
        values = plan[field]
        if not isinstance(values, list) or len(values) != 13:
            raise ValueError("thirteen weekly net cash flows required for each scenario")
        cash = [opening]
        for v in values:
            cash.append(cash[-1] + _flow(v))
        balances.append(cash)
        for suffix, start in (("", 14), ("_proposed", early), ("_deferred", late)):
            series = [value - (spend if index >= start else 0) for index, value in enumerate(cash)]
            low = min(series)
            paths[name + suffix] = {
                "weekly_closing_cash": [_money(v) for v in series[1:]],
                "trough_week": series.index(low), "trough_cash": _money(low),
                "margin": _money(low - floor), "breach_weeks": [i for i, v in enumerate(series) if v < floor],
            }
    if not any(s < b for b, s in zip(*balances)):
        raise ValueError("stress never reduces cumulative cash")
    existing = any(paths[k]["breach_weeks"] for k in ("base", "stress"))

    def capacity(start):
        if existing:
            return None
        return _money(min(min(series[start:]) for series in balances) - floor)

    def breaches(suffix):
        return any(paths[k + suffix]["breach_weeks"] for k in ("base", "stress"))

    if existing:
        decision = "restore_floor"
    elif not breaches("_proposed"):
        decision = "within_floor"
    elif not breaches("_deferred"):
        decision = "consider_deferral"
    else:
        decision = "resize_or_pause"
    return {"opening_cash": _money(opening), "minimum_cash": _money(floor), "proposed_spend": _money(spend),
            "spend_week": early, "deferred_week": late, "paths": paths, "decision": decision,
            "max_spend": capacity(early), "max_deferred_spend": capacity(late)}


def simulate_plan(audience, perimeter, plan):
    """Match the reviewed perimeter before running arithmetic on explicit assumptions."""
    _fields(perimeter, _SCOPE)
    if (not isinstance(plan, dict) or any(not isinstance(perimeter[k], str) or not perimeter[k]
                                          or plan.get(k) != perimeter[k] for k in _SCOPE)):
        raise ValueError("planning assumptions must match the reviewed observation and cut-off")
    if (not _ID.fullmatch(plan["entity_id"]) or plan["scope"] not in ("consolidated", "standalone")
            or not re.fullmatch(r"[A-Z]{3}", plan["currency"])
            or plan["unit"] not in ("units", "thousands", "millions", "billions")
            or any(not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", plan[k])
                   for k in ("period_start", "period_end", "as_of_date"))):
        raise ValueError("invalid planning perimeter")
    if not (date.fromisoformat(plan["period_start"]) <= date.fromisoformat(plan["period_end"])
            <= date.fromisoformat(plan["as_of_date"])):
        raise ValueError("invalid planning dates")
    if audience not in ("md", "ceo"):
        raise ValueError("unknown planning audience")
    calculation = _economics(plan) if audience == "md" else _liquidity(plan)
    return {"audience": audience, "as_of_date": plan["as_of_date"], "simulation": calculation,
            "external_action_authorized": False, "requires_review": True}
