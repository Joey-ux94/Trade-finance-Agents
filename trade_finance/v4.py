"""One private, reproducible assessment for the banker and the corporate team."""

import argparse
import json
import os
import sys
from decimal import Decimal, DecimalException
from fractions import Fraction
from pathlib import Path

from .amounts import _format
from .bridge import decision_bridge
from .challenge import challenge
from .direction import direction_view
from .peers import benchmark
from .intake import MAX_BYTES, load_json
from .review import _project, review
from .scenarios import run_scenarios


def _fixture(key):
    path = Path(__file__).resolve().parents[1] / "examples" / f"{key}.json"
    if path.resolve() != path or not path.is_file():
        raise ValueError("expected a bundled demonstration file")
    with path.open("rb") as source:
        return load_json(source.read(MAX_BYTES + 1))


def demo():
    return {key.replace("-", "_"): _fixture(key)
            for key in ("review", "scenarios", "peers", "controls", "decision-inputs")}


def _profiles(analysis, peers, controls, decisions, products, bridge):
    """Expose computed internal decision inputs by role. Never echo meeting scripts."""
    rows = analysis["scenarios"]
    base = analysis["baseline"]
    finance = analysis["receivables_finance"] or {}
    metrics = peers["metrics"] if peers else {}
    holds = [r["opportunity_id"] for r in decisions if r["disposition"] == "hold"]
    candidates = [r["opportunity_id"] for r in decisions if r["disposition"] == "human_review"]
    issues = controls["findings"]
    incomplete = sum(s["cash_effect"] is None for s in rows)
    low = None if incomplete else min(rows, key=lambda row: Decimal(row["cash_effect"]), default=None)
    adverse = low if low and Decimal(low["cash_effect"]) < 0 else None
    ocf = bridge["facts"].get("operating_cash_flow", {}).get("value")
    stress_share = None
    if adverse and ocf and Decimal(ocf) > 0:
        stress_share = _format(-100 * Fraction(adverse["cash_effect"]) / Fraction(ocf), 2)
    groups = {key: [k for k, product in products.items() if product == key] for key in sorted(set(products.values()))}
    supply = ("SCF", "Inventory Finance", "Receivables Finance", "Guarantees", "Documentary Trade", "Import / Export Finance")
    owners = {}
    for issue in issues:
        owners.setdefault(issue["owner"], set()).add(issue["opportunity_id"])
    return {
        "finance": dict(opening=base["opening_trade_working_capital"], closing=base["closing_trade_working_capital"],
                        change=base["change_trade_working_capital"], proxies=base["proxies"]),
        "treasurer": dict(cycle_days=base["ccc_days"],
                          cash_by_scenario={s["scenario_id"]: s["cash_effect"] for s in rows}),
        "cfo": dict(simulation_only=True, held_receivables_ids=[key for key in holds if products[key] == "Receivables Finance"],
                    gross_advance=finance.get("gross_advance"), cost=finance.get("total_cost"),
                    net_proceeds=finance.get("net_proceeds"), binding=finance.get("binding_constraints", [])),
        "analyst": dict(source_ids=base["source_ids"],
                        origins={r["opportunity_id"]: r["independent_origins"] for r in decisions}),
        "associate": dict(implied_cash=bridge["implied_trade_cash_effect"],
                          difference=bridge["unreconciled_difference"]),
        "vp": dict(products=groups, overlap_ids=sorted({f["opportunity_id"] for f in issues
                                                       if f["code"] in ("overlapping_flow", "funding_overlap")})),
        "coverage": dict(resources={k: f["value"] for k, f in bridge["facts"].items()
                                    if k in ("cash_equivalents", "committed_undrawn", "debt_due_one_year")}),
        "supply_chain": dict(inventory_change=bridge["balances_change"]["inventory"],
                             products={k: ids for k, ids in groups.items() if k in supply}),
        "associate_director": dict(cycle_gap_days=metrics.get("ccc_days", {}).get("gap"),
                                   coverage={key: row["count"] for key, row in metrics.items()}),
        "director": dict(holds=holds, owner_queue={k: sorted(ids) for k, ids in owners.items()},
                         unresolved_checks=[r["opportunity_id"] for r in decisions if r["missing_check"]]),
        "md": dict(internal_review=candidates, held_count=len(holds), total_count=len(decisions)),
        "dg": dict(owners=sorted({f["owner"] for f in issues}), findings=len(issues)),
        "ceo": dict(worst_modelled_cash=low["cash_effect"] if low else None, incomplete_scenarios=incomplete,
                    adverse_scenario=adverse["scenario_id"] if adverse else None,
                    adverse_share_of_operating_cash_pct=stress_share,
                    cycle_available=bridge["cycle_available"], proxies=base["proxies"]),
        "export": dict(holds=holds, checks=[f["code"] for f in issues if f["owner"] in ("Legal", "Export")]),
    }


def _assess(data):
    """Check all records before producing any outputs. Select one perimeter explicitly."""
    if not isinstance(data, dict) or set(data) - {"decision_inputs", "bank_terms"} != {"review", "scenarios", "peers", "controls"}:
        raise ValueError("expected review, scenarios, peers and controls")
    raw = data["review"]
    checked = review(raw)
    packet = _project(raw) if "agent_outputs" in raw else raw
    config = data["scenarios"]
    if not isinstance(config, dict):
        raise ValueError("scenarios must be an object")
    matches = [r for r in packet.get("working_capital", []) if all(
        r[k] == config.get(k) for k in ("entity_id", "period_start", "period_end", "scope", "currency", "unit"))]
    if len(matches) != 1:
        raise ValueError("select exactly one reviewed working capital record")
    record = matches[0]
    analysis = run_scenarios(record, config)
    bridge = decision_bridge(record, data.get("decision_inputs"))
    peers = None
    if data["peers"] is not None:
        if not isinstance(data["peers"], dict) or data["peers"].get("as_of_date") != checked["as_of_date"]:
            raise ValueError("peer cutoff differs from review")
        peers = benchmark(record, data["peers"])
        dated = {source["publication_date"] for source in packet["source_registry"]
                 if source["source_id"] in record["source_ids"] and source["publication_date"]}
        if data["peers"]["target"]["publication_date"] != max(dated, default=None):
            raise ValueError("benchmark publication date must match the latest dated working capital source")
    controls = challenge(packet, checked, data["controls"])
    held = set(controls["held_opportunity_ids"])
    decisions = []
    for row in checked["decisions"]:
        # An extra legal or documentary hold cannot erase the original risk status.
        hold = row["opportunity_id"] in held or row["disposition"] == "hold"
        decisions.append({**row, "disposition": "hold" if hold else row["disposition"]})
    products = {r["opportunity_id"]: r["trade_finance_product"] for r in packet["opportunity_pipeline"]}
    # Keep factual excerpts and critical review fields separate from decisions.
    # Never export meeting scripts, instructions, internal notes or raw contracts.
    direct = {s["source_id"] for s in packet["source_registry"] if s["evidence_role"] == "target"
              and s["source_type"] != "Inference"}
    files = [{
        "opportunity_id": item["opportunity_id"], "product": item["trade_finance_product"],
        "evidence": [dict(f) for f in item["evidence_basis"] if f["source_id"] in direct
                     and f["evidence_status"] in ("Published", "Filed", "Third-party")],
        "objection": item["likely_client_objection"], "constraint": item["reason_this_may_not_be_bankable"],
        "required_evidence": item["data_needed_before_pitching"],
    } for item in packet["opportunity_pipeline"]]
    notes = {key: [{"owner": f["owner"], "severity": f["severity"]} for f in controls["findings"]
                   if f["opportunity_id"] == key] for key in products}
    profiles = _profiles(analysis, peers, controls, decisions, products, bridge)
    direction = direction_view(
        record, data.get("decision_inputs"),
        [{"opportunity_id": r["opportunity_id"], "product": products[r["opportunity_id"]], "priority": r["priority"],
          "disposition": r["disposition"], "reservations": notes[r["opportunity_id"]]} for r in decisions],
        data.get("bank_terms"),
        profiles["ceo"]["worst_modelled_cash"] if profiles["ceo"]["adverse_scenario"] else None,
        (analysis["receivables_finance"] or {}).get("net_proceeds"))
    return {
        "version": "4.0", "valid": True, "as_of_date": checked["as_of_date"],
        "external_action_authorized": False, "compliance_disclaimer": checked["compliance_disclaimer"],
        "sources": [{key: row[key] for key in ("source_id", "title", "publication_date")}
                    for row in packet["source_registry"] if row["evidence_role"] == "target"],
        "terms": ({key: str(value) if isinstance(value, Decimal) else value
                   for key, value in config["receivables_finance"].items()}
                  if config["receivables_finance"] else None),
        "decisions": decisions, "analysis": analysis, "benchmark": peers, "controls": controls,
        "decision_bridge": bridge, "workfiles": files,
        "profiles": profiles, "direction": direction,
    }, record


def assess(data):
    """Return only the reviewed results, without the input record."""
    return _assess(data)[0]


def export(data, directory, *, bundle=False, synthetic=False):
    """Generate all requested outputs from one assessment. Never replace prior runs."""
    from .office import documents
    result, record = _assess(data)
    files = documents(result, record, synthetic=synthetic)
    if bundle:
        from .report import render
        files["cockpit.html"] = render(result, synthetic=synthetic).encode("utf-8")
        files["assessment.json"] = json.dumps(result, indent=2, allow_nan=False).encode("utf-8")
    _write_private(Path(directory), files)


def _write_private(directory, files):
    """Reserve a new private folder, with exclusive, owner-only file creation."""
    if directory.parent.is_symlink():
        raise ValueError("choose a private parent directory without a symbolic link")
    directory.mkdir(mode=0o700, exist_ok=False)
    created = []
    try:
        for name, content in files.items():
            path = directory / name
            with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as target:
                created.append(path)
                target.write(content)
    except OSError:
        # Never recursively delete a path or remove files we did not create.
        for path in created:
            path.unlink(missing_ok=True)
        directory.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="use only the built-in synthetic case")
    parser.add_argument("--output", choices=["json", "html", "office", "bundle", "md", "ceo", "md-json", "ceo-json"], default="json")
    parser.add_argument("--directory", type=Path, help="new directory for office or bundle outputs")
    args = parser.parse_args()
    if (args.output in ("office", "bundle")) != (args.directory is not None):
        parser.error("use --directory only and always with office or bundle")
    try:
        audience = args.output.split("-")[0]
        if audience in ("md", "ceo"):
            from .committee import brief, demo_case
            from .committee_view import render_brief
            data = demo_case(audience) if args.demo else load_json(sys.stdin.buffer.read(MAX_BYTES + 1))
            result = brief(data, audience)
            print(json.dumps(result, allow_nan=False) if args.output.endswith("-json")
                  else render_brief(result, synthetic=args.demo))
            return
        data = demo() if args.demo else load_json(sys.stdin.buffer.read(MAX_BYTES + 1))
        if args.directory is not None:
            export(data, args.directory, bundle=args.output == "bundle", synthetic=args.demo)
        elif args.output == "html":
            from .report import render
            print(render(assess(data), synthetic=args.demo))
        else:
            print(json.dumps(assess(data), allow_nan=False))
    except (UnicodeError, json.JSONDecodeError, RecursionError, DecimalException, OverflowError):
        parser.exit(2, "Invalid JSON, nesting or number. No result.\n")
    except OSError:
        parser.exit(2, "File operation failed. Use a new directory in a private writable location.\n")
    except ValueError as exc:
        parser.exit(2, f"Assessment failed: {exc}\n")


if __name__ == "__main__":
    main()
