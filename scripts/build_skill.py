"""Build the portable text-only skill, with an isolated, readable review script."""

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
    "14_REPOSITORY_MANAGER_AGENT",
)
FILES = (
    "SKILL.md", "NOTICE.md", "INTEGRATION.md", "requirements.txt", "examples/review.json",
    *(f"prompts/{name}.md" for name in PROMPTS),
    *(f"schemas/{name}" for name in SCHEMAS),
)


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def standalone():
    # Agensi executes one script in isolation. Inline the local modules and schemas
    # at build time, leaving normal imports for the declared Python dependencies.
    parts = [read("trade_finance/treasury.py"), "SCHEMAS = {"]
    for name in SCHEMAS:
        parts.append(f'    "{name}": r\'\'\'{read("schemas/" + name)}\'\'\',')
    parts.append("}\n\ndef schema_text(name):\n    return SCHEMAS[name]\n")
    review = read("trade_finance/review.py")
    parts.append("\n".join(line for line in review.splitlines() if not line.startswith("from .")))
    parts.append('if __name__ == "__main__":\n    main()\n')
    return "\n".join(parts)


def build(output):
    files = {path: read(path) for path in FILES}
    files["scripts/check_cockpit.py"] = standalone()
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
