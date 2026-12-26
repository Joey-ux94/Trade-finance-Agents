"""Build the portable text-only skill with isolated, readable Python tools."""

import ast
import io
import json
import tokenize
from pathlib import Path
from tempfile import TemporaryDirectory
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
    "22_EXPOSURE_NETWORK_AGENT",
)
FILES = (
    "SKILL.md", "NOTICE.md", "INTEGRATION.md", "requirements.txt",
    *(f"examples/{name}.json" for name in ("review", "scenarios", "peers", "controls", "exposure", "exposure-impact",
                                      "exposure-profiles", "decision-inputs", "plan-md", "plan-ceo")),
    *(f"prompts/{name}.md" for name in PROMPTS),
    *(f"schemas/{name}" for name in SCHEMAS), "schemas/cockpit-export.schema.json",
)


def read(path):
    source = ROOT / path
    if not source.is_relative_to(ROOT) or source.resolve() != source or not source.is_file():
        raise ValueError("expected a regular file inside the skill checkout")
    return source.read_text(encoding="utf-8")


def inline(name):
    """Local imports are supplied by the preceding source in each script."""
    source = read(f"trade_finance/{name}.py")
    return "\n".join(line for line in source.splitlines() if not line.startswith("from ."))


def compact(source):
    """Keep long scripts readable while omitting internal documentation in the ZIP."""
    lines = source.splitlines()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef)) and ast.get_docstring(node):
            doc = node.body[0]
            for i in range(doc.lineno - 1, doc.end_lineno):
                lines[i] = ""
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and token.line.lstrip().startswith("#"):
            lines[token.start[0] - 1] = ""
    result = "\n".join(lines)
    compile(result, "<portable>", "exec")
    return result


def standalone():
    # External dependencies apply only to the schema-based review script.
    parts = [inline("intake"), inline("amounts"), inline("treasury"), "SCHEMAS = {"]
    for name in SCHEMAS:
        schema = read("schemas/" + name)
        json.loads(schema)
        parts.append(f"    {name!r}: {schema!r},")
    parts.append("}\n\ndef schema_text(name):\n    return SCHEMAS[name]\n")
    parts.append(inline("review"))
    parts.append('if __name__ == "__main__":\n    main()\n')
    return "\n".join(parts)


def decision_helpers():
    """Share the exact same decision rules with the isolated challenge script."""
    source = read("trade_finance/review.py")
    names = ("BLOCK", "ESCALATE", "MANUAL", "MISSING", "STATUSES",
             "_index", "_lookup", "_prioritise", "_findings", "_months", "_decision_context")
    nodes = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef):
            nodes[node.name] = node
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            nodes[node.targets[0].id] = node
    return "\n\n\n".join(ast.get_source_segment(source, nodes[name]) for name in names)


ENTRYPOINT = '''
def main():
    """Read one JSON object with argument names. Never print the supplied data on error."""
    try:
        args = load_json(sys.stdin.buffer.read(INPUT_LIMIT + 1), INPUT_LIMIT)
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
    parts = [inline("intake"), "import sys\nfrom decimal import DecimalException"]
    if module == "challenge":
        parts.extend(["from collections import defaultdict\nfrom datetime import datetime, timezone",
                      decision_helpers()])
    elif module == "completeness":
        parts.append(inline("citations"))
    elif module != "citations":
        parts.append(inline("amounts"))
        if not module.startswith("exposure") and module != "steering":
            parts.append(inline("treasury"))
        if module == "direction":
            parts.append(inline("bridge"))
    parts.extend([
        inline(module),
        "INPUT_LIMIT = SEC_BYTES" if module == "connector" else "INPUT_LIMIT = MAX_BYTES",
        f"run = {function}",
        ENTRYPOINT,
    ])
    source = "\n\n".join(parts)
    return compact(source) if len(source.encode()) > 19_500 else source


def build(output):
    files = {path: read(path) for path in FILES}
    files["scripts/check_cockpit.py"] = standalone()
    files["scripts/simulate.py"] = tool("scenarios", "run_scenarios")
    files["scripts/decision_bridge.py"] = tool("bridge", "decision_bridge")
    files["scripts/steering.py"] = tool("steering", "simulate_plan")
    files["scripts/direction.py"] = tool("direction", "direction_view")
    files["scripts/benchmark.py"] = tool("peers", "benchmark")
    files["scripts/challenge.py"] = tool("challenge", "challenge")
    files["scripts/companyfacts.py"] = tool("connector", "from_companyfacts")
    files["scripts/check_sources.py"] = tool("citations", "check_sources")
    files["scripts/check_exports.py"] = tool("completeness", "check_exports")
    files["scripts/exposure.py"] = tool("exposure", "map_exposures")
    files["scripts/exposure_impact.py"] = tool("exposure_impact", "review_impacts")
    files["scripts/exposure_profiles.py"] = tool("exposure_profiles", "review_profiles")
    if len(files) > 100 or sum(len(s.encode("utf-8")) for s in files.values()) > 5_000_000:
        raise ValueError("package exceeds Agensi agent upload limits")
    output.parent.mkdir(exist_ok=True, parents=True)
    if output.parent.is_symlink() or output.is_symlink():
        raise ValueError("refusing a linked build destination")
    # A failed build must not truncate an existing release or a linked file.
    with TemporaryDirectory(dir=output.parent) as tmp:
        temporary = Path(tmp) / "skill.zip"
        with ZipFile(temporary, "x") as archive:
            for name, content in sorted(files.items()):
                # Fixed metadata gives identical builds for the same text.
                archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
        temporary.replace(output)


if __name__ == "__main__":
    path = ROOT / "dist/trade-finance-cockpit.zip"
    build(path)
    print(path)
