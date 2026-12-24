"""Build the portable text-only skill with isolated, readable Python tools."""

import ast
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ("review.schema.json", "working-capital.schema.json")
PROMPTS = (
    "00_MASTER_ORCHESTRATOR", "00_USER_ENTRYPOINT", "01_DATA_PRODUCER_AGENT",
    "02_MARKET_RESEARCH_AGENT", "03_OSINT_DISCOVERY_WARNING_AGENT",
    "04_COMPLIANCE_PRE_SCREENING_AGENT", "05_TRADE_FINANCE_OPPORTUNITY_AGENT",
    "06_ARTIFACT_BUILDER_AGENT", "06B_EXECUTIVE_BRIEF_AGENT",
    "07_CONSOLIDATED_DATA_MODEL_SCHEMA", "08_RUNBOOK", "09_DEPLOYMENT_HOWTO",
    "10_UPDATE_ON_DEMAND_AGENT", "11_UPDATE_QUARTERLY_AGENT",
    "12_CLIENT_WORKSPACE_MANAGER_AGENT", "13_GEO_ADAPTIVE_SOURCE_ROUTING_AGENT",
    "14_REPOSITORY_MANAGER_AGENT", "15_FINANCIAL_OPPORTUNITY_SIZING",
    "16_WORKING_CAPITAL_SIMULATOR", "17_PEER_BENCHMARK", "18_LEGAL_CONTRACT_REVIEW",
    "19_RED_TEAM_REVIEW", "20_EXECUTIVE_EXPORT", "21_FINANCIAL_DATA_CONNECTOR",
)
FILES = (
    "SKILL.md", "NOTICE.md", "INTEGRATION.md", "requirements.txt",
    *(f"examples/{name}.json" for name in ("review", "scenarios", "peers", "controls")),
    *(f"prompts/{name}.md" for name in PROMPTS),
    *(f"schemas/{name}" for name in SCHEMAS),
)


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def inline(name):
    """Local imports are supplied by the preceding source in each script."""
    source = read(f"trade_finance/{name}.py")
    return "\n".join(line for line in source.splitlines() if not line.startswith("from ."))


def standalone():
    # External dependencies apply only to the schema-based review script.
    parts = [inline("treasury"), "SCHEMAS = {"]
    for name in SCHEMAS:
        parts.append(f'    "{name}": r\'\'\'{read("schemas/" + name)}\'\'\',')
    parts.append("}\n\ndef schema_text(name):\n    return SCHEMAS[name]\n")
    parts.append(inline("review"))
    parts.append('if __name__ == "__main__":\n    main()\n')
    return "\n".join(parts)


def review_helpers(challenge):
    """Ship the same JSON parser rules and, for challenge, the original evidence checks."""
    source = read("trade_finance/review.py")
    names = ["_unique_pairs", "_numeric", "_invalid_constant"]
    if challenge:
        names.extend(("BLOCK", "ESCALATE", "MANUAL", "MISSING", "STATUSES",
                      "_index", "_lookup", "_prioritise", "_findings"))
    nodes = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef):
            nodes[node.name] = node
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            nodes[node.targets[0].id] = node
    return "\n\n\n".join(ast.get_source_segment(source, nodes[name]) for name in names)


CHALLENGE = '''
from collections import defaultdict


def run(packet, review_result, config):
    """Require a checked projection. Detect stale decisions before applying additional holds."""
    if (packet["source_policy"] != "free_only_strict" or packet["schema_version"] != "1.0"
            or review_result["schema_version"] != packet["schema_version"]):
        raise ValueError("expected a validated projection")
    items = _index(packet["opportunity_pipeline"], "opportunity_id")
    sources = _index(packet["source_registry"], "source_id")
    checks = _findings(packet["compliance_findings"], items, sources, packet["as_of_date"])
    for decision in review_result["decisions"]:
        key = decision["opportunity_id"]
        applicable = checks[None] | (checks[key] or {MISSING})
        status = min(applicable, key=STATUSES.index)
        priority, count = _prioritise(items[key], sources)
        if status == BLOCK:
            priority = "Blocked"
        elif status == ESCALATE and priority == "A":
            priority = "B"
        if (decision["compliance_status"] != status or decision["independent_origins"] != count
                or decision["priority"] != priority
                or decision["missing_check"] != (MISSING in applicable)
                or (decision["disposition"] == "hold") != (status in STATUSES[:4])):
            raise ValueError("review mismatch")
    return challenge(packet, review_result, config)
'''


ENTRYPOINT = '''
def main():
    """Read one JSON object with argument names. Never print the supplied data on error."""
    try:
        raw = sys.stdin.buffer.read(INPUT_LIMIT + 1)
        if len(raw) > INPUT_LIMIT:
            raise ValueError("size limit")
        args = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                          parse_float=_numeric, parse_constant=_invalid_constant)
        if not isinstance(args, dict):
            raise ValueError("expected an object")
        result = run(**args)
        output = json.dumps(result, allow_nan=False)
    except (ValueError, TypeError, KeyError, AttributeError, DecimalException,
            RecursionError, OverflowError):
        print(json.dumps({"valid": False, "error": "Invalid input. Check arguments, data and size."}))
        raise SystemExit(2)
    print(output)


if __name__ == "__main__":
    main()
'''


def tool(module, function):
    # The hosted agent receives one independent script at a time, without a package directory.
    parts = []
    if module != "challenge":
        parts.append(inline("treasury"))
    limit = 32_000_000 if module == "connector" else 2_000_000
    parts.extend([
        inline(module),
        "import json\nimport sys\nfrom decimal import Decimal, DecimalException",
        review_helpers(module == "challenge"),
        f"INPUT_LIMIT = {limit}",
        CHALLENGE if module == "challenge" else f"run = {function}",
        ENTRYPOINT,
    ])
    return "\n\n".join(parts)


def build(output):
    files = {path: read(path) for path in FILES}
    files["scripts/check_cockpit.py"] = standalone()
    files["scripts/simulate.py"] = tool("scenarios", "run_scenarios")
    files["scripts/benchmark.py"] = tool("peers", "benchmark")
    files["scripts/challenge.py"] = tool("challenge", "challenge")
    files["scripts/companyfacts.py"] = tool("connector", "from_companyfacts")
    if len(files) > 100 or sum(len(s.encode("utf-8")) for s in files.values()) > 5_000_000:
        raise ValueError("package exceeds Agensi agent upload limits")
    output.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(output, "w") as archive:
        for name, content in sorted(files.items()):
            # Fixed metadata gives identical builds for the same text.
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    path = ROOT / "dist/trade-finance-cockpit.zip"
    build(path)
    print(path)
