"""Map stakes, commitments and gaps around one investor. Unknown facts stay unknown."""

import re
from datetime import date, datetime, timezone
from fractions import Fraction

from .amounts import _ID, _amount, _format, _visible

_KINDS = ("guarantee", "capacity_purchase", "loan", "prepayment", "purchase_order", "equity_commitment")
_LINKS = ("lease", "supply", "financing", "ownership", "other")
# Already paid out: a loss of value, not a new cash call.
_SPENT = ("prepayment", "loan")
_SEARCH = ("investor_filing", "ownership_declaration", "investee_filing", "public_register", "joint_release", "press")
_ROLES = ("operating", "holding", "special_purpose", "group_of_unnamed")
_STAKES = {
    "declared": {"percent", "source_ids"},
    "calculated": {"shares_held", "shares_outstanding", "held_on", "outstanding_on", "source_ids"},
    "minimum": {"shares_held", "shares_outstanding", "held_on", "outstanding_on", "source_ids"},
    "estimated": {"low", "high", "assumption", "source_ids"},
    "conditional": {"condition", "source_ids"},
    "not_held": {"source_ids"},
    "not_published": set(),
}
_DATE_GAP_DAYS = 120
NOTICE = ("Internal analysis. Extreme cases, not forecasts. The map cannot change a score or a priority "
          "and never releases a hold.")


def _object(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(f"invalid fields in {label}")
    return value


def _rows(value, label, limit, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= limit:
        raise ValueError(f"invalid list of {label}")
    return value


def _text(value, label, limit=400):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"expected text for {label}")
    return _visible(value)


def _key(value, label):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"invalid {label}")
    return value


def _choice(value, options, label):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"invalid {label}")
    return value


def _day(value, cutoff, label):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"expected YYYY-MM-DD for {label}")
    day = date.fromisoformat(value)
    if day > cutoff:
        raise ValueError(f"{label} is after the review date")
    return day


def _sources(value, registry, label):
    if (not isinstance(value, list) or not 0 < len(value) <= 20
            or any(not isinstance(v, str) or v not in registry for v in value)):
        raise ValueError(f"missing or unknown source for {label}")
    return list(dict.fromkeys(value))


def _percent(value):
    number = _amount("percent", value)
    if number is None or number > 100:
        raise ValueError("percent outside 0 to 100")
    return number


def _stake(raw, registry, cutoff):
    status = raw.get("status") if isinstance(raw, dict) else None
    _choice(status, _STAKES, "stake status")
    _object(raw, {"status", *_STAKES[status]}, "stake")
    out = {"status": status, "low": None, "high": None, "note": None, "line": "solid",
           "source_ids": _sources(raw["source_ids"], registry, "stake") if _STAKES[status] else []}
    warnings = []
    if status == "declared":
        low = high = _percent(raw["percent"])
        label = _format(low, 2) + "%"
    elif status in ("calculated", "minimum"):
        held, total = (_amount(k, raw[k]) for k in ("shares_held", "shares_outstanding"))
        if held is None or not total or held > total:
            raise ValueError("invalid share counts in stake")
        days = [_day(raw[k], cutoff, k) for k in ("held_on", "outstanding_on")]
        if abs((days[0] - days[1]).days) > _DATE_GAP_DAYS:
            warnings.append("share_dates_apart")
        low = held / total * 100
        high = None if status == "minimum" else low
        label = (">=" if status == "minimum" else "") + _format(low, 2) + "%"
    elif status == "estimated":
        low, high = _percent(raw["low"]), _percent(raw["high"])
        if low > high:
            raise ValueError("invalid estimate range")
        out.update(note=_text(raw["assumption"], "assumption"), line="dashed")
        label = f"{_format(low, 2)}-{_format(high, 2)}%"
    else:
        low = high = None
        out["line"] = "dotted"
        label = {"not_held": "no stake held"}.get(status, "not published")
        if status == "conditional":
            out["note"] = _text(raw["condition"], "condition")
            label = "not held yet"
    out.update(label=label, low=None if low is None else _format(low, 2),
               high=None if high is None else _format(high, 2))
    return out, warnings


def _gaps(rows, missing, provisional):
    out, seen = [], set()
    for raw in _rows(rows, "gaps", 40):
        _object(raw, {"field", "searched", "next_step", "owner", "question"}, "gap")
        field = raw["field"]
        if not isinstance(field, str) or field not in missing or field in seen:
            raise ValueError("gap recorded twice or for a known fact")
        seen.add(field)
        places = [_choice(p, _SEARCH, "search place") for p in _rows(raw["searched"], "search places", 20)]
        if provisional:
            if places != ["investor_filing"] or raw["next_step"] == "investor_filing":
                raise ValueError("document-only gap requires the filing and a separate next step")
        elif len(set(places)) < 2:
            raise ValueError("a gap needs at least two different places searched")
        out.append({"field": field, "searched": list(dict.fromkeys(places)),
                    "next_step": _choice(raw["next_step"], (*_SEARCH, "ask_company"), "next step"),
                    "owner": _text(raw["owner"], "owner", 120), "question": _text(raw["question"], "question")})
    if seen != set(missing):
        raise ValueError("every unknown fact needs a gap with its search record")
    return out


def _entity(raw, registry, cutoff, known, provisional):
    _object(raw, {"entity_id", "name", "named", "role", "stake", "stake_value", "value_source_ids", "commitments", "gaps"},
            "entity")
    if type(raw["named"]) is not bool:
        raise ValueError("named must be true or false")
    stake, warnings = _stake(raw["stake"], registry, cutoff)
    if not raw["named"] and stake["status"] != "not_published":
        raise ValueError("unnamed counterparties cannot carry a stake")
    if (_choice(raw["role"], _ROLES, "role") == "group_of_unnamed") is raw["named"]:
        raise ValueError("role does not match named")
    value = _amount("stake_value", raw["stake_value"])
    if value is not None:
        _sources(raw["value_source_ids"], registry, "stake value")
        if stake["status"] in ("conditional", "not_held"):
            raise ValueError("a conditional right or an unheld company has no stake value")
    elif raw["value_source_ids"] != []:
        raise ValueError("source supplied for a missing stake value")
    missing = [] if raw["named"] else ["identity"]
    if stake["status"] == "not_published":
        missing.append("stake")
    if value is None and stake["status"] != "not_held":
        missing.append("stake_value")
    commitments = []
    for item in _rows(raw["commitments"], "commitments", 40):
        _object(item, {"commitment_id", "kind", "amount", "timing", "may_overlap_with", "source_ids"}, "commitment")
        name = _key(item["commitment_id"], "commitment_id")
        if name in known:
            raise ValueError("duplicate commitment_id")
        amount = _amount("commitment", item["amount"])
        known[name] = {
            "commitment_id": name, "kind": _choice(item["kind"], _KINDS, "commitment kind"), "amount": amount,
            "timing": _choice(item["timing"], ("effective", "conditional"), "timing"),
            "may_overlap_with": item["may_overlap_with"],
            "source_ids": _sources(item["source_ids"], registry, "commitment"),
        }
        commitments.append(known[name])
        if amount is None:
            missing.append(f"commitment:{name}")
    return {"entity_id": raw["entity_id"], "name": _text(raw["name"], "name", 120), "named": raw["named"],
            "role": raw["role"],
            "stake": stake, "stake_value": value, "value_source_ids": raw["value_source_ids"],
            "commitments": commitments, "gaps": _gaps(raw["gaps"], missing, provisional), "warnings": warnings}


def _scenario(raw, entities, links, liquidity):
    _object(raw, {"scenario_id", "entity_ids"}, "scenario")
    ids = _rows(raw["entity_ids"], "scenario entities", 60, 1)
    if any(not isinstance(i, str) or i not in entities for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("unknown or repeated entity in scenario")
    chosen = [entities[i] for i in ids]
    present = {c["commitment_id"] for e in chosen for c in e["commitments"]}
    cash = {"effective": Fraction(0), "conditional": Fraction(0)}
    loss, unknown, overlaps = Fraction(0), [], []
    for entity in chosen:
        if entity["stake_value"] is None and entity["stake"]["status"] != "not_held":
            unknown.append(f"{entity['entity_id']}:stake_value")
        else:
            loss += entity["stake_value"] or 0
        for item in entity["commitments"]:
            if item["amount"] is None:
                unknown.append(f"{entity['entity_id']}:commitment:{item['commitment_id']}")
            elif item["may_overlap_with"] in present:
                overlaps.append(item["commitment_id"])
            elif item["kind"] in _SPENT:
                loss += item["amount"]
            else:
                cash[item["timing"]] += item["amount"]
    linked = {b for a, b in links if a in ids and b in entities} | {a for a, b in links if b in ids}
    total = sum(cash.values())
    return {
        "scenario_id": _text(raw["scenario_id"], "scenario_id", 120), "entity_ids": ids,
        "cash_effective": _format(cash["effective"], 6), "cash_conditional": _format(cash["conditional"], 6),
        "stake_loss": _format(loss, 6),
        "cash_to_liquidity": _format(total / liquidity, 2) if liquidity else None,
        "unquantified": sorted(unknown), "excluded_overlaps": sorted(overlaps),
        "linked_outside": sorted(linked - set(ids)), "complete": not unknown,
    }


def _groups(entities, owners, links, liquidity):
    """Add up companies under one controller, since they may fail together."""
    heads = {}
    for name in entities:
        head, seen = name, {name}
        while head in owners:
            head = owners[head]
            if head in seen:
                raise ValueError("control chain loops")
            seen.add(head)
        heads.setdefault(head, []).append(name)
    return [_scenario({"scenario_id": head, "entity_ids": members}, entities, links, liquidity)
            for head, members in heads.items() if len(members) > 1]


def map_exposures(config):
    """Return labels, coverage, gaps and extreme cases from reviewed facts."""
    provisional = False
    if isinstance(config, dict) and "document_only" in config:
        config = config.copy()
        provisional = config.pop("document_only")
        if type(provisional) is not bool:
            raise ValueError("invalid document_only")
    _object(config, {"schema_version", "as_of_date", "currency", "unit", "source_registry", "investor",
                     "entities", "links", "scenarios"}, "exposure map")
    if config["schema_version"] != "1.0":
        raise ValueError("unsupported schema_version")
    cutoff = _day(config["as_of_date"], datetime.now(timezone.utc).date(), "as_of_date")
    if not isinstance(config["currency"], str) or not re.fullmatch(r"[A-Z]{3}", config["currency"]):
        raise ValueError("invalid currency")
    _choice(config["unit"], ("units", "thousands", "millions", "billions"), "unit")
    registry = {}
    for row in _rows(config["source_registry"], "sources", 500, 1):
        _object(row, {"source_id", "title"}, "source")
        if _key(row["source_id"], "source_id") in registry:
            raise ValueError("duplicate source_id")
        registry[row["source_id"]] = _text(row["title"], "source title")
    investor = _object(config["investor"], {"name", "liquidity", "declared_equity_total", "source_ids"}, "investor")
    _sources(investor["source_ids"], registry, "investor")
    liquidity, declared = (_amount(k, investor[k]) for k in ("liquidity", "declared_equity_total"))
    entities, known = {}, {}
    for raw in _rows(config["entities"], "entities", 60, 1):
        if not isinstance(raw, dict) or _key(raw.get("entity_id"), "entity_id") in {*entities, "investor"}:
            raise ValueError("invalid or duplicate entity")
        entities[raw["entity_id"]] = _entity(raw, registry, cutoff, known, provisional)
    for item in known.values():
        other = item["may_overlap_with"]
        # One direction only, otherwise two entries could hide each other.
        if other is not None and (not isinstance(other, str) or other not in known or other == item["commitment_id"]
                                  or known[other]["may_overlap_with"] is not None or known[other]["amount"] is None):
            raise ValueError("invalid overlap reference")
    links, pairs, owners = [], [], {}
    for raw in _rows(config["links"], "links", 200):
        _object(raw, {"from_id", "to_id", "kind", "amount", "percent", "control", "source_ids"}, "link")
        ends = (raw["from_id"], raw["to_id"])
        # "investor" can only be owned, by an upstream holder.
        if any(not isinstance(e, str) for e in ends) or ends[0] == ends[1] or ends[0] not in entities or (
                ends[1] not in entities and (ends[1] != "investor" or raw["kind"] != "ownership")):
            raise ValueError("invalid link")
        if not all(entities[e]["named"] for e in ends if e in entities):
            raise ValueError("unnamed counterparties cannot be linked")
        amount = _amount("link", raw["amount"])
        percent = None if raw["percent"] is None else _percent(raw["percent"])
        if type(raw["control"]) is not bool or raw["kind"] != "ownership" and (raw["control"] or percent is not None):
            raise ValueError("control and percent apply to ownership links only")
        if raw["control"] and ends[1] in owners:
            raise ValueError("a company cannot have two controlling holders")
        if raw["control"]:
            owners[ends[1]] = ends[0]
        pairs.append(ends)
        links.append({"from_id": ends[0], "to_id": ends[1], "kind": _choice(raw["kind"], _LINKS, "link kind"),
                      "amount": None if amount is None else _format(amount, 6), "control": raw["control"],
                      "percent": None if percent is None else _format(percent, 2),
                      "source_ids": _sources(raw["source_ids"], registry, "link")})
    groups = _groups(entities, owners, pairs, liquidity)
    scenarios = [_scenario(raw, entities, pairs, liquidity) for raw in _rows(config["scenarios"], "scenarios", 20)]
    if len({s["scenario_id"] for s in scenarios}) != len(scenarios):
        raise ValueError("duplicate scenario_id")
    mapped = sum((e["stake_value"] for e in entities.values() if e["named"] and e["stake_value"]), Fraction(0))
    reason = "declared_total_unknown" if not declared else "mapped_exceeds_declared" if mapped > declared else None
    for entity in entities.values():
        if entity["stake_value"] is not None:
            entity["stake_value"] = _format(entity["stake_value"], 6)
        for item in entity["commitments"]:
            if item["amount"] is not None:
                item["amount"] = _format(item["amount"], 6)
    return {
        "schema_version": "1.0", "as_of_date": config["as_of_date"], "currency": config["currency"],
        "unit": config["unit"], "sources": registry,
        "investor": {"name": _text(investor["name"], "investor name", 120), "source_ids": investor["source_ids"],
                     "liquidity": None if liquidity is None else _format(liquidity, 6)},
        "entities": list(entities.values()), "links": links, "groups": groups, "scenarios": scenarios,
        "coverage": {"mapped": _format(mapped, 6), "declared": None if declared is None else _format(declared, 6),
                     "percent": None if reason else _format(mapped / declared * 100, 2), "reason": reason},
        "gap_count": sum(len(e["gaps"]) for e in entities.values()),
        "document_only": provisional, "external_action_authorized": False,
        "requires_review": True, "notice": NOTICE,
    }
