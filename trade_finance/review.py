"""Offline checks for a projected cockpit. No network, persistence or outreach."""

import json
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, DecimalException
from itertools import islice

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from .contract import schema_text
from .intake import MAX_BYTES, load_json
from .treasury import calculate_working_capital

BLOCK = "publicly_blocking_or_prohibited_indicator_identified"
ESCALATE = "requires_compliance_escalation_before_discussion"
MANUAL = "manual_review_required"
MISSING = "not_performed_source_or_tool_unavailable"
STATUSES = (BLOCK, ESCALATE, MANUAL, MISSING, "conditional_jurisdiction",
            "conditional_routine", "no_public_red_flag_identified")
DISCLAIMER = (
    "This is a public-source pre-screening only, not a formal compliance clearance. "
    "Internal Compliance, Sanctions, KYC, AML, Export Control and Credit processes "
    "remain required before any client discussion, pitch or transaction."
)


def _validator():
    # Resolve relative references locally, including in the single-file distribution.
    name = "working-capital.schema.json"
    wc = json.loads(schema_text(name), parse_float=Decimal)
    registry = Registry().with_resource(name, Resource.from_contents(wc))
    return Draft202012Validator(json.loads(schema_text("review.schema.json")),
                                registry=registry, format_checker=FormatChecker())


VALIDATOR = _validator()


def _explain(error):
    """Quote only our contract. Never echo supplied values or unknown keys."""
    detail = ""
    if error.validator == "required" and isinstance(error.instance, dict):
        detail = ", missing " + ", ".join(k for k in error.validator_value if k not in error.instance)
    elif error.validator == "enum":
        detail = ", allowed " + " | ".join(map(str, error.validator_value))
    elif error.validator == "additionalProperties":
        detail = ", remove fields outside the contract"
    return f"{error.json_path}: failed {error.validator} check{detail}"


def _index(rows, key):
    index = {row[key]: row for row in rows}
    if len(index) != len(rows):
        raise ValueError(f"duplicate {key}")
    return index


def _lookup(index, key):
    if key not in index:
        raise ValueError("unresolved source reference")
    return index[key]


def _prioritise(item, sources):
    origins = set()
    for fact in item["evidence_basis"]:
        source = _lookup(sources, fact["source_id"])
        if source["evidence_role"] == "osint":
            raise ValueError("keep OSINT outside evidence_basis")
        if (fact["evidence_status"] in ("Published", "Filed", "Third-party")
                and source["evidence_role"] == "target"
                and source["source_type"] != "Inference"
                and source["freshness"] in ("Current", "Recent")):
            origins.add(source["origin_id"].casefold())
    score = item["score"]
    if not origins and (score >= 4 or item["confidence_level"] == "High"):
        raise ValueError("score or confidence requires direct target evidence")
    if item["osint_support_only"] and not origins:
        raise ValueError("OSINT needs independent direct corroboration")
    material = item["is_material"] and len(origins) >= 2
    if score == 5 and not material:
        raise ValueError("score 5 requires materiality and two independent origins")
    priority = {1: "Drop", 2: "C"}.get(score, "B")
    if score >= 4 and material and item["confidence_level"] != "Low":
        priority = "A"
    return priority, len(origins)


def _findings(rows, opportunities, sources, cutoff):
    by_id = defaultdict(set)
    for row in _index(rows, "finding_id").values():
        key, status = row["opportunity_id"], row["compliance_status"]
        if key is not None and key not in opportunities:
            raise ValueError("unknown opportunity in compliance finding")
        checked = row["checked_on"]
        if checked and checked > cutoff:
            raise ValueError("check after as_of_date")
        refs = [_lookup(sources, ref) for ref in row["source_refs"]]
        primary = [s for s in refs if s["evidence_role"] == "compliance"
                   and s["source_type"] == "Regulatory"]
        dated = any(s["freshness"] == "Current" and s["collection_date"] == checked
                    for s in primary)
        if status in STATUSES[4:] and (checked != cutoff or not dated):
            raise ValueError("favourable finding requires same-run regulatory evidence")
        if status == BLOCK and not dated:
            raise ValueError("blocking indicator needs dated primary evidence")
        by_id[key].add(status)
    return by_id


def _project(packet):
    """Select the review fields from agents 01–05. Never silently omit a finding."""
    header = {"schema_version", "as_of_date", "source_policy"}
    agents = packet["agent_outputs"]
    if (set(packet) != header | {"agent_outputs"} or not isinstance(agents, dict)
            or set(agents) != {"01", "02", "03", "04", "05"}
            or not all(isinstance(agent, dict) for agent in agents.values())):
        raise ValueError("expected a complete envelope for agents 01 through 05")

    def records(agent, field):
        rows = agents[agent].get(field)
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"agent {agent} requires a {field} array of objects")
        return rows

    def select(row, definition):
        fields = VALIDATOR.schema["$defs"][definition]["properties"]
        return {key: row[key] for key in fields if key in row}

    sources = {}
    for agent in ("01", "02", "03", "04"):
        for source in records(agent, "source_registry"):
            key = source.get("source_id")
            if not isinstance(key, str) or sources.setdefault(key, source) != source:
                raise ValueError("invalid or conflicting source_id across agents")
            if agent == "03" and source.get("evidence_role") != "osint":
                raise ValueError("agent 03 sources must remain OSINT")

    findings = records("04", "compliance_findings")
    metadata = agents["04"].get("pipeline_metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("invalid compliance metadata")
    items = records("05", "opportunity_pipeline")
    if any(row.get("compliance_status", MISSING) != MISSING for row in items):
        raise ValueError("expected provisional agent 05 output before compliance review")
    return {
        **{key: packet[key] for key in header},
        "source_registry": [select(row, "source") for row in sources.values()],
        "opportunity_pipeline": [select(row, "opportunity") for row in items],
        "compliance_findings": [select(row, "finding") for row in findings],
        "working_capital": records("01", "working_capital"),
    }


def _months(start, end):
    """Elapsed calendar months. A partial month counts as a whole one."""
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    return (b.year - a.year) * 12 + b.month - a.month + (b.day > a.day)


def _decision_context(packet):
    """Derive effective dispositions from the checked projection for both entry points."""
    if packet["source_policy"] != "free_only_strict" or packet["schema_version"] != "1.0":
        raise ValueError("expected a validated projection")
    cutoff = packet["as_of_date"]
    today = datetime.now(timezone.utc).date().isoformat()
    if cutoff > today:
        raise ValueError("future as_of_date")
    sources = _index(packet["source_registry"], "source_id")
    for s in sources.values():
        published, collected = s["publication_date"], s["collection_date"]
        if s["legal_status_estimate"] != "Allowed":
            raise ValueError("unapproved source")
        if collected > today or (published or collected) > cutoff or (published and published > collected):
            raise ValueError("invalid source chronology")
    opportunities = _index(packet["opportunity_pipeline"], "opportunity_id")
    findings = _findings(packet["compliance_findings"], opportunities, sources, cutoff)
    decisions = []
    for key, item in opportunities.items():
        priority, count = _prioritise(item, sources)
        applicable = findings[None] | (findings[key] or {MISSING})
        status = min(applicable, key=STATUSES.index)
        if status == BLOCK:
            priority = "Blocked"
        elif status == ESCALATE and priority == "A":
            priority = "B"
        if status in STATUSES[:4]:
            disposition = "hold"
        elif priority in ("C", "Drop"):
            disposition = "monitor" if priority == "C" else "drop"
        else:
            disposition = "human_review"
        decisions.append({
            "opportunity_id": key, "priority": priority, "independent_origins": count,
            "compliance_status": status, "disposition": disposition,
            "missing_check": MISSING in applicable,
        })
    return sources, opportunities, findings, decisions


def review(packet):
    """Check one parsed packet. Raises ValueError rather than returning partial results."""
    metadata = {}
    if isinstance(packet, dict) and "agent_outputs" in packet:
        envelope = packet
        packet = _project(envelope)
        metadata = envelope["agent_outputs"]["04"].get("pipeline_metadata", {})
    # Never log free text, unknown keys or the full validation exception.
    problems = list(dict.fromkeys(map(_explain, islice(VALIDATOR.iter_errors(packet), 5))))
    if problems:
        raise ValueError("; ".join(problems))
    cutoff = packet["as_of_date"]
    sources, _, findings, decisions = _decision_context(packet)
    for s in sources.values():
        # Rules can stay in force for decades. Target evidence cannot stay recent.
        if (s["evidence_role"] == "target" and s["freshness"] in ("Current", "Recent") and s["publication_date"]
                and _months(s["publication_date"], cutoff) > 24):
            raise ValueError("freshness label contradicts a publication date over 24 months before as_of_date")
    if "compliance_screening_status" in metadata:
        statuses = {row["compliance_status"] for row in decisions} | findings[None]
        expected = min(statuses, key=STATUSES.index, default=MISSING)
        if metadata["compliance_screening_status"] != expected:
            raise ValueError("reconcile compliance summary with individual findings")

    observations, seen = [], set()
    for record in packet.get("working_capital", []):
        key = tuple(record[k] for k in ("entity_id", "scope", "period_start", "period_end"))
        if key in seen:
            raise ValueError("duplicate working capital observation")
        seen.add(key)
        if record["period_end"] > cutoff:
            raise ValueError("working capital period exceeds as_of_date")
        covers_close = False
        for ref in record["source_ids"]:
            source = _lookup(sources, ref)
            if source["evidence_role"] != "target" or source["source_type"] == "Inference":
                raise ValueError("working capital requires direct target sources")
            if (source["publication_date"] or source["collection_date"]) >= record["period_end"]:
                covers_close = True
        if not covers_close:
            raise ValueError("working capital sources precede period end")
        observations.append(calculate_working_capital(record))
    return {
        "schema_version": "1.0", "as_of_date": cutoff, "valid": True,
        "external_action_authorized": False, "compliance_disclaimer": DISCLAIMER,
        "decisions": decisions, "working_capital": observations,
    }


def main():
    """Read exactly one UTF-8 JSON object from standard input."""
    try:
        data = load_json(sys.stdin.buffer.read(MAX_BYTES + 1))
        result = review(data)
    except (UnicodeError, json.JSONDecodeError, RecursionError, DecimalException, OverflowError):
        result = {"valid": False, "error": "invalid JSON, nesting or number"}
    except ValueError as exc:
        result = {"valid": False, "error": str(exc)}
    print(json.dumps(result, allow_nan=False))
    if not result["valid"]:
        raise SystemExit(2)
