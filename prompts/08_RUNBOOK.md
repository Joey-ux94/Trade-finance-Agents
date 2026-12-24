# RUNBOOK — HOW TO USE THE TRADE FINANCE COCKPIT PROMPTS
# Version 3.2.0

## Recommended usage

Do not run the entire cockpit in one single prompt unless you have to.

Use the prompts in this order:

1. `00_MASTER_ORCHESTRATOR.md`
   - Classify with `00_USER_ENTRYPOINT.md` and plan the private workspace with `12_CLIENT_WORKSPACE_MANAGER_AGENT.md`.
2. `13_GEO_ADAPTIVE_SOURCE_ROUTING_AGENT.md`
3. `01_DATA_PRODUCER_AGENT.md`
4. `02_MARKET_RESEARCH_AGENT.md`
5. `03_OSINT_DISCOVERY_WARNING_AGENT.md`
6. `05_TRADE_FINANCE_OPPORTUNITY_AGENT.md`
7. `04_COMPLIANCE_PRE_SCREENING_AGENT.md`
8. `07_CONSOLIDATED_DATA_MODEL_SCHEMA.md`
9. `06B_EXECUTIVE_BRIEF_AGENT.md`
10. `06_ARTIFACT_BUILDER_AGENT.md`
11. `14_REPOSITORY_MANAGER_AGENT.md` (plan only)

## Recommended pipeline

### Step 1 — Evidence pack

Run:

- Geo-Adaptive Source Routing Agent;
- Data Producer Agent;
- Market Research Agent;
- OSINT Discovery & Warning Agent.

Output: source registry, factual datasets, sector context, OSINT warnings, data gaps.

### Step 2 — Analysis pack

Run:

- Trade Finance Opportunity Detection Agent;
- Compliance Pre-Screening Agent.

Output: opportunity pipeline, trade finance heatmap, compliance pre-screening status, anti-overselling controls.

### Step 3 — Consolidation

Merge all outputs into the consolidated data model.

Apply: deduplication, contradiction resolution, evidence hierarchy, freshness assessment, materiality filtering.

Use the competent authority for legal measures and the applicable filing or restatement for accounting facts. Compare scope, effective date and units before resolving conflicts. Retain unresolved differences as limitations, outside scoring.

Indicative hierarchy for corporate data:

1. official filings;
2. client-published sources;
3. regulators / official registries;
4. international organisations;
5. reputable third-party sources;
6. OSINT public signals;
7. inference;
8. proxy.

Apply 04 and 07 after scoring. For automation see `INTEGRATION.md` and `schemas/review.schema.json`. Check source IDs, origins, amounts, dates and the effective status of each candidate before rendering. If no runner exists, record the manual review and unperformed checks.

### Step 4 — Brief and artifact generation

Run 06B and 06 on the same reconciled snapshot. Lead with the brief.

Input: consolidated cockpit data model.

Output: Executive Brief followed by the React / TypeScript / Tailwind artifact, subject to the master’s mode exceptions.

## Single-pass emergency mode

If you need a single prompt, paste:

1. `00_MASTER_ORCHESTRATOR.md`;
2. the user documents / sources;
3. this instruction:

```markdown
Run in the strictest available execution mode. If external browsing/tools are unavailable, use Document-Only Mode. Do not claim to have checked sources that were not actually accessed. Consolidate first. Apply holds and surface gaps. Return the brief followed by the artifact for supported data.
```

## Critical operational rules

- Never claim a source was checked if it was not.
- Never treat statutory accounts as consolidated group data unless explicitly stated.
- Never treat OSINT as verified evidence unless official or corroborated.
- Never present compliance pre-screening as clearance.
- Never convert every risk into a product opportunity.
- Every score above 3 needs evidence.
- Every score of 5 needs a material issue and two independent direct origins under 05.
- If the data is weak, keep the angle but reduce confidence.
- If exposure is indirect, say indirect.
- If unavailable, say `Not publicly disclosed`.
- If not checked, say `Not performed — source/tool not available`.

## Best practice for client meetings

The final cockpit should help the user answer:

1. What is the client's business issue?
2. Where is cash or risk trapped?
3. Which flows, entities or geographies are material?
4. What is publicly evidenced?
5. What is inferred?
6. What must be validated with the client?
7. Which trade finance angles are worth raising?
8. Which angles should be avoided until better evidence or compliance review?

## Geo-adaptive source routing sequence

For each run, start by identifying the reduced perimeter. Use only countries, zones, listing markets, legal entities, supplier regions and trade corridors evidenced by the uploaded documents or actually accessed public sources.

Then activate macro/trade/news sources only where relevant. Examples: use GCC-Stat, Arab Monetary Fund, Zawya or Mubasher only if the company has Middle East / GCC exposure. Use ADB, CNA, Nikkei Asia, The Edge, Economic Times or Digitimes only if APAC exposure exists. Use Eurostat, ECB, national customs and statistics, or central banks only if Europe exposure exists.

Every activated source must carry an access profile: API-friendly, RSS-friendly, open-data friendly, scrape-friendly, fragile or avoid. Fragile or paywalled sources must be displayed visibly in the cockpit as warnings.

# END OF RUNBOOK
