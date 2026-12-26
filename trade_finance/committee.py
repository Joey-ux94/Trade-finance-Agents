"""Generate one committee brief at a time from the original, rechecked V4 inputs."""

from copy import deepcopy
from fractions import Fraction

from .steering import _SCOPE, simulate_plan


def demo_case(audience):
    """Extend the demonstration only. O1 remains suspended even with the highest profit."""
    from .v4 import demo, _fixture
    if audience not in ("md", "ceo"):
        raise ValueError("unknown audience")
    data = demo()
    data["plan"] = _fixture("plan-" + audience)
    if audience == "md":
        raw = data["review"]
        source = raw["source_registry"][0]
        raw["source_registry"].extend([
            dict(source, source_id="R1", origin_id="synthetic-reg", title="Synthetic regulatory review",
                 evidence_role="compliance", source_type="Regulatory"),
            dict(source, source_id="T1", origin_id="synthetic-terms", title="Synthetic assignment agreements"),
        ])
        for key in ("O2", "O3"):
            item = deepcopy(raw["opportunity_pipeline"][0])
            item["opportunity_id"] = key
            item["likely_client_objection"] = "La ligne existante pourrait coûter moins cher."
            item["data_needed_before_pitching"] = "Comparer les offres sur des factures distinctes et sans litige."
            raw["opportunity_pipeline"].append(item)
            raw["compliance_findings"].append({
                "opportunity_id": key, "finding_id": "F" + key, "scope": "Entity",
                "compliance_status": "conditional_routine", "source_refs": ["R1"],
                "evidence_basis": "Synthetic review", "limitation": "Example only", "checked_on": raw["as_of_date"],
            })
            position = deepcopy(data["controls"]["positions"][0])
            position.update(opportunity_id=key, flow_id="lot-" + key, assumptions_supported=True, already_financed=False)
            position["contract"].update(source_id="T1", locator="Article 2", law_and_forum_reviewed=True,
                                         transfer_permitted=True, notice_addressed=True, perfection_addressed=True,
                                         recourse_reviewed=True, disputes_or_setoff=False)
            data["controls"]["positions"].append(position)
    return data


def _bank(result, model):
    board = result["direction"]["managing_director"]
    economics = {row["opportunity_id"]: row for row in model["deals"]} if model else {}
    files = {f["opportunity_id"]: f for f in result["workfiles"]}
    if not economics.keys() <= files.keys():
        raise ValueError("unknown deal in assumptions")
    rows = []
    for row in board["rows"]:
        key = row["opportunity_id"]
        cost = economics.get(key)
        file = files[key]
        status = row["disposition"]
        # Never pass a blocked file to the economic shortlist, even at a high margin.
        if status == "human_review":
            if not file["evidence"] or any(f["opportunity_id"] == key for f in result["controls"]["findings"]):
                status = "verify"
            elif not cost or cost["missing"]:
                status = "incomplete"
            else:
                status = "ranked" if cost["above_hurdle"] else "below_hurdle"
        rows.append({"opportunity_id": key, "status": status, "product": row["product"],
                     "first_owner": row["first_owner"], "disposition": row["disposition"],
                     "objection": file["objection"], "required_evidence": file["required_evidence"],
                     "evidence": file["evidence"], "economics": cost,
                     "closing_balance": row["closing_balance"],
                     "annual_income_per_10bp": row["annual_income_per_10bp"]})
    ranked = sorted((r for r in rows if r["status"] == "ranked"),
                    key=lambda r: (-Fraction(r["economics"]["economic_profit"]), r["opportunity_id"]))
    return {"ranked_ids": [r["opportunity_id"] for r in ranked], "rows": rows,
            "hurdle_pct": model["annual_hurdle_pct"] if model else None,
            "horizon_days": model["horizon_days"] if model else None,
            "diligence_first": board["lead_opportunity_id"]}


def _company(result, model):
    profile = result["profiles"]["ceo"]
    chief = result["direction"]["chief_executive"]
    driver = None
    if profile["adverse_scenario"]:
        case = next(r for r in result["analysis"]["scenarios"] if r["scenario_id"] == profile["adverse_scenario"])
        key = min(("receivables", "inventory", "payables"), key=lambda k: Fraction(case[k + "_cash_effect"]))
        driver = {"driver": key, "amount": case[key + "_cash_effect"], "total": case["cash_effect"]}
    return {"allocation": chief["allocation"], "levers": chief["levers"], "facts": result["direction"]["facts"],
            "downside": driver, "incomplete_scenarios": profile["incomplete_scenarios"],
            "cycle_available": profile["cycle_available"], "plan": model}


def brief(data, audience):
    """Project allow-listed fields only. An audience is selected by the caller, never by a document."""
    from .v4 import assess
    if not isinstance(data, dict) or audience not in ("md", "ceo"):
        raise ValueError("unknown committee request")
    source = dict(data)
    plan = source.pop("plan", None)
    if source.get("bank_terms") is not None:
        raise ValueError("omit bank_terms from separate committee runs")
    result = assess(source)
    base = result["analysis"]["baseline"]
    scope = {k: base[k] if k != "as_of_date" else result[k] for k in _SCOPE}
    model = simulate_plan(audience, scope, plan)["simulation"] if plan is not None else None
    if audience == "md" and plan is not None:
        flows = {row["opportunity_id"]: row.get("flow_id") for row in source["controls"].get("positions", [])}
        if any(flows.get(d["opportunity_id"]) != d["flow_id"] for d in plan["deals"]):
            raise ValueError("economic assumptions must match the reviewed flow")
    # Corporate material is not a hidden tab of the banker's report.
    body = _bank(result, model) if audience == "md" else _company(result, model)
    return {"audience": audience, "perimeter": scope, "external_action_authorized": False,
            "requires_review": True, "source_ids": base["source_ids"],
            "sources": [s for s in result["sources"] if audience == "md" or s["source_id"] in base["source_ids"]],
            **body}
