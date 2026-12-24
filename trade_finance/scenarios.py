"""Independent working-capital sensitivities and one illustrative receivables draw."""

from fractions import Fraction

from .treasury import _ID, _amount, _format, calculate_working_capital


_PERIMETER = ("entity_id", "scope", "period_start", "period_end", "currency", "unit")
_CHANGES = ("dso_change_days", "dio_change_days", "dpo_change_days")
_RATES = ("eligibility_pct", "advance_pct", "annual_rate_pct", "fee_pct")
_LIMITS = ("facility_headroom", "debtor_headroom")


def _require_fields(row, fields, label):
    if not isinstance(row, dict) or set(row) != set(fields):
        raise ValueError(f"missing or unexpected fields in {label}")


def _scenario_value(value, places=6):
    return _format(value, places) if value is not None else None


def _sensitivity(record, baseline, shifts):
    """Rebuild exact ratios before applying shifts, including Agent 01 proxies."""
    _require_fields(shifts, ("scenario_id", *_CHANGES), "scenario")
    if not isinstance(shifts["scenario_id"], str) or not _ID.fullmatch(shifts["scenario_id"]):
        raise ValueError("invalid scenario_id")
    for key in _CHANGES:
        if type(shifts[key]) is not int or abs(shifts[key]) > 999_999_999:
            raise ValueError(f"{key} must be a signed integer of up to nine digits")

    days = baseline["period_days"]
    warnings = []

    def adjust(metric, balance, flow, fallback, sign):
        shift = shifts[f"{metric}_change_days"]
        if baseline[f"{metric}_days"] is None:
            warnings.append(f"{metric}: unavailable baseline")
            # An unchanged leg contributes no incremental cash, even if its
            # absolute level is unknown. The cycle itself stays unavailable.
            return None, None if shift else Fraction(0)
        if record.get(flow) is None:
            warnings.append(f"{metric}: proxy using {fallback} in place of {flow}")
            flow = fallback
        volume = _amount(flow, record[flow])
        opening, closing = (f"{balance}_open", f"{balance}_close")
        average = (_amount(opening, record[opening]) + _amount(closing, record[closing])) / 2
        target = average * days / volume + shift
        if target < 0:
            raise ValueError(f"{metric} change implies a negative target")
        return target, sign * shift * volume / days

    dso, ar = adjust("dso", "trade_receivables", "credit_sales", "revenue", -1)
    dio, stock = adjust("dio", "inventory", "cost_of_sales", None, -1)
    dpo, ap = adjust("dpo", "trade_payables", "credit_purchases", "purchases", 1)
    ccc = None if None in (dso, dio, dpo) else dso + dio - dpo
    cash = None if None in (ar, stock, ap) else ar + stock + ap
    if cash is None:
        warnings.append("cash_effect: missing inputs for a requested change")
    return {
        **shifts,
        "dso_days": _scenario_value(dso, 2),
        "dio_days": _scenario_value(dio, 2),
        "dpo_days": _scenario_value(dpo, 2),
        "ccc_days": _scenario_value(ccc, 2),
        "receivables_cash_effect": _scenario_value(ar),
        "inventory_cash_effect": _scenario_value(stock),
        "payables_cash_effect": _scenario_value(ap),
        "cash_effect": _scenario_value(cash),
        "warnings": warnings,
    }


def _receivables_draw(record, terms):
    """Price a single advance on closing receivables with up-front deductions."""
    _require_fields(terms, (*_RATES, *_LIMITS, "tenor_days", "day_basis"), "receivables_finance")
    amounts = {key: _amount(key, terms[key]) for key in _LIMITS}
    for key in _RATES:
        value = _amount(key, terms[key])
        if value is not None and value > 100:
            raise ValueError(f"{key} must be between 0 and 100")
        amounts[key] = None if value is None else value / 100
    tenor, basis = terms["tenor_days"], terms["day_basis"]
    if tenor is not None and (type(tenor) is not int or not 1 <= tenor <= 999_999_999):
        raise ValueError("tenor_days must be a positive integer of up to nine digits")
    if basis is not None and (type(basis) is not int or basis not in (360, 365)):
        raise ValueError("day_basis must be 360 or 365")

    closing = _amount("trade_receivables_close", record["trade_receivables_close"])
    missing = [key for key in (*_RATES, *_LIMITS, "tenor_days", "day_basis") if terms[key] is None]
    if closing is None:
        missing.append("trade_receivables_close")

    eligible = gross = interest = fee = total = net = None
    binding = []
    if closing is not None and amounts["eligibility_pct"] is not None:
        eligible = closing * amounts["eligibility_pct"]
    if eligible is not None and all(amounts[key] is not None for key in ("advance_pct", *_LIMITS)):
        caps = {"advance_base": eligible * amounts["advance_pct"],
                **{key: amounts[key] for key in _LIMITS}}
        gross = min(caps.values())
        binding = [key for key, cap in caps.items() if cap == gross]
        if None not in (amounts["annual_rate_pct"], tenor, basis):
            interest = gross * amounts["annual_rate_pct"] * tenor / basis
        if amounts["fee_pct"] is not None:
            fee = gross * amounts["fee_pct"]
        if interest is not None and fee is not None:
            total = interest + fee
            if total > gross:
                raise ValueError("up-front cost exceeds gross advance")
            net = gross - total

    return {
        "eligible_receivables": _scenario_value(eligible),
        "gross_advance": _scenario_value(gross),
        "interest_cost": _scenario_value(interest),
        "fee_cost": _scenario_value(fee),
        "total_cost": _scenario_value(total),
        "net_proceeds": _scenario_value(net),
        "binding_constraints": binding,
        "warnings": [f"missing {key}" for key in missing],
    }


def run_scenarios(working_capital_record: dict, config: dict) -> dict:
    """Run on one previously reviewed observation. No combined financing/cash total."""
    baseline = calculate_working_capital(working_capital_record)
    _require_fields(config, (*_PERIMETER, "scenarios", "receivables_finance"), "config")
    for key in _PERIMETER:
        if config[key] != baseline[key]:
            raise ValueError(f"{key} differs from working capital record")
    rows, terms = config["scenarios"], config["receivables_finance"]
    if not isinstance(rows, list) or (not rows and terms is None):
        raise ValueError("provide a scenarios array and at least one scenario or financing case")
    scenarios, seen = [], set()
    for row in rows:
        result = _sensitivity(working_capital_record, baseline, row)
        if result["scenario_id"] in seen:
            raise ValueError("duplicate scenario_id")
        seen.add(result["scenario_id"])
        scenarios.append(result)
    return {
        "baseline": baseline,
        "scenarios": scenarios,
        "receivables_finance": None if terms is None else _receivables_draw(working_capital_record, terms),
        "warnings": [
            "Illustrative assumptions only. Timing changes are neither earnings nor recurring savings.",
            "Do not sum scenarios or add financing proceeds to operating cash effects.",
        ],
    }
