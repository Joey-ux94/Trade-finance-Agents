"""Independent internal holds for a validated review and structured public terms."""

import re
from collections import Counter
from datetime import date


_KINDS = {
    "Receivables Finance": "assignment",
    "Documentary Trade": "documentary_credit",
    "Guarantees": "guarantee",
}
_UNKNOWN = {"-", "unknown", "none", "null", "n/a", "na", "not disclosed", "not publicly disclosed"}
_POSITION = {"opportunity_id", "flow_id", "assumptions_supported", "already_financed", "contract"}
_COMMON = {"kind", "source_id", "locator", "law_and_forum_reviewed"}
_PRESENTATION = {"rules", "expiry_date", "presentation_date", "presentation_place_confirmed",
                 "required_documents", "available_documents", "discrepancies"}
_TERMS = {
    "assignment": {"transfer_permitted", "notice_addressed", "perfection_addressed",
                   "recourse_reviewed", "disputes_or_setoff"},
    "documentary_credit": _PRESENTATION | {"shipment_date", "latest_shipment_date", "presentation_days"},
    "guarantee": _PRESENTATION | {"independent_undertaking", "demand_terms_reviewed",
                                   "automatic_extension"},
}


def _control_fields(row, allowed):
    if not isinstance(row, dict) or row.keys() - allowed:
        raise ValueError("invalid controls object or unexpected field")


def _flags(row, *keys):
    for key in keys:
        if row.get(key) is not None and type(row[key]) is not bool:
            raise ValueError(f"{key} must be boolean or null")


def _control_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 300:
        raise ValueError("expected a non-empty control string of at most 300 characters")
    label = " ".join(value.split()).casefold()
    if label in _UNKNOWN:
        raise ValueError("use null for unverified control fields")
    return label


def _documents(values):
    if values is None:
        return None
    if not isinstance(values, list):
        raise ValueError("expected an array of document or discrepancy labels")
    labels = {_control_text(value) for value in values}
    if len(labels) != len(values):
        raise ValueError("duplicate document or discrepancy label")
    return labels


def _control_date(value):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("expected YYYY-MM-DD or null")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("invalid calendar date") from None


def _presentation(terms, cutoff, flag):
    credit = terms["kind"] == "documentary_credit"
    expected = "UCP 600" if credit else "URDG 758"
    if terms.get("rules") is None or _control_text(terms["rules"]) != expected.casefold():
        flag("rules_review", "Legal", f"Check incorporation and exclusions. This checklist covers {expected} only.")
    _flags(terms, "presentation_place_confirmed")
    if not terms.get("presentation_place_confirmed"):
        flag("place_unverified", "Export", "Confirm the permitted place, channel, time zone and bank cut-off.")
    expiry = _control_date(terms.get("expiry_date"))
    presented = _control_date(terms.get("presentation_date"))
    if not expiry or not presented:
        flag("dates_missing", "Export", "Confirm the operative expiry and actual or planned presentation date.")
    if expiry and (expiry < cutoff or (presented and presented > expiry)):
        flag("expiry_review", "Legal", "Expiry has passed or presentation is after expiry. Check receipt and amendments.")
    elif expiry and (expiry == cutoff or presented == expiry):
        flag("expiry_boundary", "Export", "Check local cut-off and bank opening before relying on same-day delivery.")

    required = _documents(terms.get("required_documents"))
    available = _documents(terms.get("available_documents"))
    if not required or not available or not required.issubset(available):
        flag("documents_incomplete", "Export", "Reconcile required documents against the available set and versions.")
    discrepancies = _documents(terms.get("discrepancies"))
    if discrepancies is None or discrepancies:
        flag("discrepancies_open", "Export", "Complete document examination and resolve discrepancies with the bank.")
    if not credit:
        _flags(terms, "independent_undertaking", "demand_terms_reviewed", "automatic_extension")
        if not terms.get("independent_undertaking") or not terms.get("demand_terms_reviewed"):
            flag("demand_review", "Legal", "Check independence, claim conditions, demand wording and supporting statements.")
        if terms.get("automatic_extension") is not False:
            flag("extension_review", "Legal", "Confirm rollover, non-extension notice period and effective termination.")
        return

    shipment = _control_date(terms.get("shipment_date"))
    latest = _control_date(terms.get("latest_shipment_date"))
    days = terms.get("presentation_days")
    if days is not None and (type(days) is not int or days < 0):
        raise ValueError("presentation_days must be a non-negative integer or null")
    if not shipment or not latest or days is None:
        flag("shipment_terms_missing", "Export", "Check the shipment dates and applicable calendar-day window.")
    if shipment and latest and shipment > latest:
        flag("late_shipment", "Export", "Shipment exceeds the stated latest shipment date. Check amendments.")
    if shipment and presented:
        elapsed = (presented - shipment).days
        if elapsed < 0 or (days is not None and elapsed > days):
            flag("presentation_window", "Export", "Reconcile shipment and presentation against the stated window.")


def _contract(terms, product, sources, cutoff, flag):
    expected = _KINDS.get(product)
    if terms is None:
        flag("contract_missing" if expected else "manual_instrument", "Legal",
             "Refer the missing terms or unsupported instrument to counsel.")
        return
    _control_fields(terms, _COMMON | set().union(*_TERMS.values()))
    kind = terms.get("kind")
    if not isinstance(kind, str) or kind not in _TERMS:
        raise ValueError("unknown contract kind")
    _control_fields(terms, _COMMON | _TERMS[kind])
    if kind != expected:
        flag("manual_instrument", "Legal", "The product has no matching checklist. Obtain instrument-specific advice.")
    ref = terms.get("source_id")
    if ref is not None and (not isinstance(ref, str) or ref not in sources):
        raise ValueError("unknown contract source")
    source = sources.get(ref, {})
    locator = terms.get("locator")
    if (not source or source["evidence_role"] != "target"
            or source["source_type"] not in ("Corporate", "Legal filing")
            or source["freshness"] not in ("Current", "Recent") or locator is None):
        flag("contract_evidence", "Legal", "Locate the operative clause and amendments in a current public document.")
    if locator is not None:
        _control_text(locator)
    _flags(terms, "law_and_forum_reviewed")
    if not terms.get("law_and_forum_reviewed"):
        flag("law_and_forum", "Legal", "Confirm governing law, jurisdiction and mandatory local rules with counsel.")
    if kind == "assignment":
        _flags(terms, *_TERMS[kind])
        if not terms.get("transfer_permitted"):
            flag("transfer_review", "Legal", "Check transfer restrictions, consent and debtor defences.")
        if not terms.get("notice_addressed") or not terms.get("perfection_addressed"):
            flag("priority_review", "Legal", "Verify applicable notice, registration, perfection and priority requirements.")
        if not terms.get("recourse_reviewed") or terms.get("disputes_or_setoff") is not False:
            flag("dilution_review", "Treasury", "Quantify disputed amounts, set-off, dilution and recourse before sizing.")
    else:
        _presentation(terms, cutoff, flag)


def challenge(packet, review_result, config):
    """Combine review(packet) holds and independent challenges without altering inputs."""
    _control_fields(config, {"positions"})
    rows = config.get("positions", [])
    if not isinstance(rows, list):
        raise ValueError("positions must be an array")
    if (not isinstance(packet, dict) or not isinstance(packet.get("opportunity_pipeline"), list)
            or not isinstance(packet.get("source_registry"), list) or not packet.get("as_of_date")):
        raise ValueError("expected the validated review projection")
    items = {item["opportunity_id"]: item for item in packet["opportunity_pipeline"]}
    sources = {source["source_id"]: source for source in packet["source_registry"]}
    cutoff = _control_date(packet["as_of_date"])
    if (not isinstance(review_result, dict) or review_result.get("valid") is not True
            or review_result.get("external_action_authorized") is not False
            or review_result.get("as_of_date") != packet["as_of_date"]
            or not isinstance(review_result.get("decisions"), list)):
        raise ValueError("expected a validated review for this cut-off")
    decisions = {}
    for decision in review_result["decisions"]:
        if (not isinstance(decision, dict) or not isinstance(decision.get("opportunity_id"), str)
                or decision["opportunity_id"] in decisions
                or type(decision.get("independent_origins")) is not int
                or decision["independent_origins"] < 0
                or decision.get("disposition") not in ("hold", "human_review", "monitor", "drop")):
            raise ValueError("invalid review decision")
        if decision["disposition"] != "hold" and (
            decision.get("missing_check") is not False or decision.get("priority") == "Blocked"
            or decision.get("compliance_status") not in ("conditional_routine", "conditional_jurisdiction",
                                                         "no_public_red_flag_identified")
        ):
            raise ValueError("inconsistent pre-screen hold")
        decisions[decision["opportunity_id"]] = decision
    if decisions.keys() != items.keys():
        raise ValueError("review does not cover this opportunity set")

    positions, flows = {}, Counter()
    for row in rows:
        _control_fields(row, _POSITION)
        key, flow = row.get("opportunity_id"), row.get("flow_id")
        if not isinstance(key, str) or key not in items or key in positions:
            raise ValueError("unknown or duplicate control opportunity_id")
        if flow is not None:
            if (not isinstance(flow, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", flow)
                    or flow.casefold() in _UNKNOWN):
                raise ValueError("invalid flow_id")
            flows[flow.casefold()] += 1
        _flags(row, "assumptions_supported", "already_financed")
        positions[key] = row

    findings = []
    prior = {key for key, decision in decisions.items() if decision["disposition"] == "hold"}
    for key, item in items.items():
        def flag(code, owner, message, severity="hold"):
            findings.append({"opportunity_id": key, "code": code, "severity": severity,
                             "owner": owner, "message": message})

        if key in prior:
            flag("compliance_hold", "Compliance", "Keep the pre-screen hold until the underlying findings are resolved.")
        if key not in positions:
            flag("controls_missing", "Analyst", "Supply flow, funding, assumption and contract checks for this opportunity.")
            continue
        row = positions[key]
        if not row.get("assumptions_supported") or not decisions[key]["independent_origins"]:
            flag("unsupported_assumptions", "Analyst", "Validate eligibility, volumes and timing against direct evidence.")
        elif decisions[key]["independent_origins"] == 1 or item["confidence_level"] == "Low":
            flag("limited_corroboration", "Analyst", "Obtain an independent source and challenge the downside case.", "review")
        flow = row.get("flow_id")
        if not flow:
            flag("flow_unknown", "Treasury", "Identify the underlying invoice pool, shipment or obligation.")
        elif flows[flow.casefold()] > 1:
            flag("overlapping_flow", "Treasury", "Reconcile alternatives on the same flow. Do not add their benefits.")
        if row.get("already_financed") is not False:
            flag("funding_overlap", "Treasury", "Reconcile prior financing and pledged amounts before sizing headroom.")
        _contract(row.get("contract"), item["trade_finance_product"], sources, cutoff, flag)

    held = {f["opportunity_id"] for f in findings if f["severity"] == "hold"}
    return {
        "held_opportunity_ids": sorted(held),
        "additional_held_opportunity_ids": sorted(held - prior),
        "findings": findings,
        "external_action_authorized": False,
        "disclaimer": "Internal checks of supplied terms only. Qualified legal and documentary review remains required.",
    }
