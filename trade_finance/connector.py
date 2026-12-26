"""Offline adapter for public SEC Company Facts JSON (US GAAP, USD, annual 10-K)."""

import re
from datetime import date, datetime, timedelta, timezone

from .treasury import _amount, _format, calculate_working_capital

_SEC_FLOWS = {
    "revenue": ("Revenues", "SalesRevenueNet", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    "cost_of_sales": ("CostOfGoodsAndServicesSold", "CostOfRevenue"),
}
_SEC_BALANCES = {
    "inventory": ("InventoryNet",),
    "trade_payables": ("AccountsPayableTradeCurrent",),
}
_SEC_REVIEW = {
    "trade_receivables": ("AccountsReceivableNetCurrent",),
    "trade_payables": ("AccountsPayableCurrent",),
}


def _sec_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("expected YYYY-MM-DD for SEC date")
    return date.fromisoformat(value)


def _sec_filing(facts, cutoff, accession):
    """Select a filing first, even if the newest filing lacks a familiar revenue tag."""
    filings = {}
    for concept, series in facts.items():
        if not isinstance(series, dict) or not isinstance(series.get("units"), dict):
            raise ValueError("invalid SEC concept")
        rows = series["units"].get("USD", [])
        if not isinstance(rows, list):
            raise ValueError("invalid USD fact series")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("invalid SEC fact")
            if row.get("form") not in ("10-K", "10-K/A") or row.get("fp") != "FY":
                continue
            filed = _sec_date(row.get("filed"))
            if filed > cutoff:
                continue
            key = row.get("accn")
            if not isinstance(key, str) or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", key):
                raise ValueError("invalid SEC accession")
            group = filings.setdefault(key, (filed, row["form"], {}))
            if group[:2] != (filed, row["form"]):
                raise ValueError("inconsistent SEC accession metadata")
            group[2].setdefault(concept, []).append(row)

    if not filings:
        raise ValueError("no FY 10-K USD facts by cut-off")
    latest = max(group[0] for group in filings.values())
    if accession is None:
        matches = [key for key, group in filings.items() if group[0] == latest]
        if len(matches) != 1:
            raise ValueError("multiple latest filings, specify accession")
        accession = matches[0]
    if not isinstance(accession, str) or accession not in filings:
        raise ValueError("requested filing unavailable at cut-off")
    filed, form, rows = filings[accession]
    if form != "10-K":
        raise ValueError("review amended filing manually")
    return accession, filed, rows, filed < latest


def _sec_period(rows, filed):
    periods = set()
    for concept in _SEC_FLOWS["revenue"]:
        for row in rows.get(concept, []):
            start, end = _sec_date(row.get("start")), _sec_date(row.get("end"))
            if 364 <= (end - start).days + 1 <= 371 and 0 <= (filed - end).days < 364:
                periods.add((start, end))
    if len(periods) != 1:
        raise ValueError("cannot resolve a unique current annual revenue period")
    start, end = periods.pop()
    if start == date.min or any(end < _sec_date(row.get("end")) <= filed
                                for row in rows.get("Assets", [])):
        raise ValueError("inconsistent SEC reporting period")
    return start, end


def _confirmations(record, evidence):
    """Turn withheld balances into questions. Previews never enter the record."""
    items = []
    for name in _SEC_REVIEW:
        held = [e for e in evidence if e["field"].startswith(name) and not e["applied"]]
        if not held:
            continue
        amounts = {side: {e["value"] for e in held if e["field"] == f"{name}_{side}"} for side in ("open", "close")}
        complete = all(len(values) == 1 for values in amounts.values())
        item = {
            "field": name, "applied": False,
            "concepts": sorted({e["concept"] for e in held}), "locators": [e["locator"] for e in held],
            **{side: next(iter(values)) if len(values) == 1 else None for side, values in amounts.items()},
            "question": "Does the filing note confirm that this balance contains trade items only? "
                        "If not, use the trade-only amounts from the note.",
        }
        if name == "trade_receivables":
            preview = None
            if complete:
                trial = {**record, **{f"{name}_{side}": item[side] for side in amounts}}
                preview = calculate_working_capital(trial)["dso_days"]
            item["indicative_dso_days"] = preview
        items.append(item)
    return items


def from_companyfacts(companyfacts, as_of_date, *, accession=None, collection_date=None):
    """Stage one annual filing. Inspect filing notes and all unmapped balances before use."""
    cutoff = _sec_date(as_of_date)
    today = datetime.now(timezone.utc).date()
    collected = today if collection_date is None else _sec_date(collection_date)
    if cutoff > today or collected > today:
        raise ValueError("future SEC date")
    if not isinstance(companyfacts, dict) or not isinstance(companyfacts.get("facts"), dict):
        raise ValueError("expected SEC Company Facts object")
    cik = companyfacts.get("cik")
    if type(cik) not in (int, str) or not re.fullmatch(r"[0-9]{1,10}", str(cik)) or int(cik) < 1:
        raise ValueError("invalid SEC CIK")
    issuer = f"CIK{int(cik):010d}"
    facts = companyfacts["facts"].get("us-gaap")
    if not isinstance(facts, dict):
        raise ValueError("expected US GAAP facts")
    accn, filed, rows, older = _sec_filing(facts, cutoff, accession)
    if filed > collected:
        raise ValueError("SEC filing after collection")
    start, end = _sec_period(rows, filed)
    source_id = f"sec-{accn}"
    source = {
        "source_id": source_id, "origin_id": accn, "source_type": "Legal filing",
        "title": f"SEC {issuer} Form 10-K {accn}", "evidence_role": "target",
        "publication_date": filed.isoformat(), "collection_date": collected.isoformat(),
        "legal_status_estimate": "Allowed", "freshness": "Not assessed",
    }
    record = {
        "entity_id": issuer, "scope": "consolidated", "unit": "units", "currency": "USD",
        "period_start": start.isoformat(), "period_end": end.isoformat(),
        "source_ids": [source_id], "purchases": None,
    }
    evidence = []
    warnings = [
        "Reconcile the issuer, consolidation, taxonomy, amendments and trade-only perimeter to the filing.",
        "Credit sales and purchases are unavailable in this mapping. Never substitute cost of sales for purchases.",
    ]
    if older:
        warnings.append("A later annual filing or amendment exists by the cut-off. Review restatements.")

    def extract(field, concepts, begin, finish, *, hold=False):
        candidates = []
        for concept in concepts:
            for row in rows.get(concept, []):
                if row.get("start") != begin or row.get("end") != finish:
                    continue
                value = _amount(field, row.get("val"))
                if value is None:
                    raise ValueError("missing SEC fact value")
                candidates.append({
                    "field": field, "source_id": source_id, "concept": f"us-gaap:{concept}",
                    "start": begin, "end": finish, "value": _format(value, 6), "unit": "USD",
                    "locator": f"{accn} / us-gaap:{concept} / {begin or 'instant'} / {finish}",
                })
        values = {item["value"] for item in candidates}
        use = len(values) == 1 and not hold
        evidence.extend(dict(item, applied=use) for item in candidates)
        if len(values) > 1:
            warnings.append(f"{field}: conflicting facts, check the filing")
        if hold:
            if candidates:
                warnings.append(f"{field}: generic balance withheld pending trade-only review")
            elif field.startswith("trade_receivables"):
                warnings.append(f"{field}: no matching USD fact")
        else:
            record[field] = values.pop() if use else None
            if not candidates:
                warnings.append(f"{field}: no matching USD fact")

    for field, concepts in _SEC_FLOWS.items():
        extract(field, concepts, start.isoformat(), end.isoformat())
    for boundary, day in (("open", start - timedelta(days=1)), ("close", end)):
        for name, concepts in _SEC_BALANCES.items():
            extract(f"{name}_{boundary}", concepts, None, day.isoformat())
        for name, concepts in _SEC_REVIEW.items():
            field = f"{name}_{boundary}"
            if record.setdefault(field, None) is None:
                extract(field, concepts, None, day.isoformat(), hold=True)

    return {
        "as_of_date": as_of_date, "source_registry": [source], "working_capital": [record],
        "filing_url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn.replace('-', '')}/{accn}-index.htm",
        "evidence": evidence, "confirmations": _confirmations(record, evidence),
        "warnings": warnings, "requires_review": True,
    }
