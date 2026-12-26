"""Decision inputs for a Managing Director and for a chief executive, from one reviewed observation."""

from fractions import Fraction

from .amounts import _ID, _amount, _format
from .bridge import _USES, _facts, _signed
from .treasury import calculate_working_capital

# Only these products finance a balance that the observation contains.
_FLOWS = {"Receivables Finance": "trade_receivables", "SCF": "trade_payables", "Inventory Finance": "inventory"}
_PRODUCTS = (*_FLOWS, "Guarantees", "Documentary Trade", "Import / Export Finance", "ESG-linked Trade",
             "FX / Risk Management", "Trade-related Cash Management", "Other")
_STAGES = ("human_review", "hold", "monitor", "drop")
_PRIORITIES = ("A", "B", "C", "Drop", "Blocked")
# Compliance can stop a file, so its answer comes before any other work.
_FIRST = ("Compliance", "Legal", "Treasury", "Analyst", "Export")
_DRIVERS = (("dso", ("credit_sales", "revenue")), ("dio", ("cost_of_sales",)), ("dpo", ("credit_purchases", "purchases")))


def _exact(row, fields, label):
    if not isinstance(row, dict) or set(row) != set(fields):
        raise ValueError(f"missing or unexpected fields in {label}")


def _money(value):
    return None if value is None else _format(value, 6)


def _percent(key, value):
    amount = _amount(key, value)
    if amount is not None and amount > 100:
        raise ValueError(f"{key} must be between 0 and 100")
    return amount


def _portfolio(record, opportunities, bank_terms):
    if not isinstance(opportunities, list) or len(opportunities) > 100:
        raise ValueError("opportunities must be a list of at most 100 rows")
    if bank_terms is not None and not isinstance(bank_terms, dict):
        raise ValueError("bank_terms must be an object")
    rows, terms = [], dict(bank_terms or {})
    for item in opportunities:
        _exact(item, ("opportunity_id", "product", "priority", "disposition", "reservations"), "opportunity")
        key = item["opportunity_id"]
        if not isinstance(key, str) or not _ID.fullmatch(key) or any(r["opportunity_id"] == key for r in rows):
            raise ValueError("invalid or duplicate opportunity_id")
        if (item["product"] not in _PRODUCTS or item["disposition"] not in _STAGES
                or item["priority"] not in _PRIORITIES or not isinstance(item["reservations"], list)):
            raise ValueError("invalid product, priority, disposition or reservations")
        blocking = []
        for note in item["reservations"]:
            _exact(note, ("owner", "severity"), "reservation")
            if note["owner"] not in _FIRST or note["severity"] not in ("hold", "review"):
                raise ValueError("invalid reservation")
            if note["severity"] == "hold":
                blocking.append(note["owner"])
        if blocking and item["disposition"] != "hold":
            raise ValueError("an opportunity with a blocking reservation must stay on hold")
        flow = _FLOWS.get(item["product"])
        opening, closing = ((_amount(flow, record[f"{flow}_{end}"]) for end in ("open", "close"))
                            if flow else (None, None))
        average = None if None in (opening, closing) else (opening + closing) / 2
        income = None
        if key in terms:
            term = terms.pop(key)
            _exact(term, ("share_pct", "margin_pct"), "bank_terms")
            if not flow:
                raise ValueError("bank_terms need a product with a published balance")
            share, margin = (_percent(k, term[k]) for k in ("share_pct", "margin_pct"))
            if None not in (average, share, margin):
                income = average * share * margin / 10_000
        rows.append({
            "opportunity_id": key, "product": item["product"], "priority": item["priority"],
            "disposition": item["disposition"], "blocking_reservations": len(blocking),
            "first_owner": min(blocking, key=_FIRST.index, default=None), "flow": flow,
            "closing_balance": _money(closing), "average_balance": _money(average),
            # Order of magnitude on the whole balance. It is neither a volume won nor a price.
            "annual_income_per_10bp": _money(None if average is None else average / 1000),
            "assumed_annual_income": _money(income),
        })
    if terms:
        raise ValueError("bank_terms name an unknown opportunity")
    rows.sort(key=lambda r: (_STAGES.index(r["disposition"]), _PRIORITIES.index(r["priority"]),
                             r["blocking_reservations"], -Fraction(r["closing_balance"] or 0)))
    lead = rows[0] if rows else None
    step = {"human_review": "open_internal_review", "hold": "clear_reservations_first"}.get(
        lead and lead["disposition"], "commit_no_team")
    return {"decision": step, "lead_opportunity_id": lead["opportunity_id"] if step != "commit_no_team" else None,
            "rows": rows}


def _allocation(facts):
    known = {key: Fraction(row["value"]) for key, row in facts.items()}
    cash_flow = known.get("operating_cash_flow")
    missing = [key for key in ("operating_cash_flow", *_USES) if key not in known]
    free = None if None in (cash_flow, known.get("capital_expenditure")) else cash_flow - known["capital_expenditure"]
    returns = (known["dividends"] + known["share_buybacks"]) if {"dividends", "share_buybacks"} <= set(known) else None
    left = None if missing else cash_flow - sum(known[key] for key in _USES)
    share = None if None in (free, returns) or free <= 0 else _format(100 * returns / free, 1)
    return {"free_cash_flow": _money(free), "shareholder_returns": _money(returns),
            "returns_share_of_free_cash_flow_pct": share, "left_after_uses": _money(left), "missing": missing}


def direction_view(working_capital_record, decision_inputs=None, opportunities=None, bank_terms=None,
                   stress_cash_effect=None, funding_net_proceeds=None):
    """Rank where a team can work and price each trade-off in days of collection. It decides nothing."""
    record = working_capital_record
    base = calculate_working_capital(record)
    facts = _facts(base, decision_inputs)
    levers, speeds = [], []
    for driver, names in _DRIVERS:
        name = next((n for n in names if record.get(n) is not None), None)
        volume = None if name is None else _amount(name, record[name])
        speeds.append(None if volume is None else volume / base["period_days"])
        levers.append({"driver": driver, "cash_per_day": _money(speeds[-1]),
                       "basis": name, "proxy": bool(name and name != names[0])})
    day = speeds[0]

    def case(code, amount):
        # Collection days show the size of an amount. They are not a target.
        need = None if amount is None else max(Fraction(0), amount)
        days = None if need is None or not day else _format(need / day, 1)
        return {"code": code, "amount": _money(need), "collection_days": days}

    allocation = _allocation(facts)
    left = allocation["left_after_uses"]
    cash, debt = (facts.get(key, {}).get("value") for key in ("cash_equivalents", "debt_due_one_year"))
    gap = None if None in (cash, debt) else Fraction(debt) - Fraction(cash)
    stress = None if stress_cash_effect is None else -_signed("operating_cash_flow", stress_cash_effect)
    trade_offs = [case("uses_above_cash_flow", None if left is None else -Fraction(left)),
                  case("short_debt_above_cash", gap), case("modelled_stress", stress)]
    if funding_net_proceeds is not None:
        trade_offs.append(case("hypothetical_draw", _amount("funding_net_proceeds", funding_net_proceeds)))
    return {
        "managing_director": _portfolio(record, [] if opportunities is None else opportunities, bank_terms),
        "chief_executive": {"allocation": allocation, "levers": levers, "trade_offs": trade_offs,
                            "cash_after_stress": None if None in (cash, stress) else _money(Fraction(cash) - stress)},
        "facts": facts, "source_ids": base["source_ids"], "external_action_authorized": False,
        "notice": "Orders of magnitude for an internal decision. No forecast, price, credit approval or client contact.",
    }
