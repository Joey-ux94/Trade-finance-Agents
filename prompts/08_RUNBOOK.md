# RUNBOOK — HOW TO USE THE TRADE FINANCE COCKPIT PROMPTS
# Version 4.0.0

## Recommended usage

Do not run the entire cockpit in one single prompt unless you have to.

Use the prompts in this order:

1. `00_MASTER_ORCHESTRATOR.md`
   - Classify with `00_USER_ENTRYPOINT.md` and plan the private workspace with `12_CLIENT_WORKSPACE_MANAGER_AGENT.md`.
2. `13_GEO_ADAPTIVE_SOURCE_ROUTING_AGENT.md`
3. `01_DATA_PRODUCER_AGENT.md` (optional 21 staging before extraction)
4. `02_MARKET_RESEARCH_AGENT.md`
5. `03_OSINT_DISCOVERY_WARNING_AGENT.md`
6. `22_EXPOSURE_NETWORK_AGENT.md` (when stakes, guarantees or partner financing are disclosed, with a role and an official site for each company)
7. `05_TRADE_FINANCE_OPPORTUNITY_AGENT.md`
8. `04_COMPLIANCE_PRE_SCREENING_AGENT.md` (then repeat the company profile check of 22 with the alerts found)
9. `07_CONSOLIDATED_DATA_MODEL_SCHEMA.md`
10. Optional V4 assessment with 15–19, then reconcile under 07.
11. `06B_EXECUTIVE_BRIEF_AGENT.md`
12. `06_ARTIFACT_BUILDER_AGENT.md`
13. `20_EXECUTIVE_EXPORT.md` (requested internal formats only)
14. `14_REPOSITORY_MANAGER_AGENT.md` (plan only)

## Recommended pipeline

### Step 1 — Evidence pack

For public SEC Company Facts data, optionally use `21_FINANCIAL_DATA_CONNECTOR.md` to stage one supported filing. Verify the issuer, accession, units, scope, tagged concepts and dates against the original filing before using any amounts. Preserve unresolved balances as gaps. The connector works offline and does not run automatically.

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

### Step 4 — Optional V4 assessment

Use the original review input and a separate configuration for the selected entity, consolidation scope, period, currency and unit. Follow section 5 of 07. Keep the original snapshot for comparison.

| Module | Check before reporting |
|---|---|
| `15_FINANCIAL_OPPORTUNITY_SIZING.md` | Reconcile eligibility, advance rate, both headrooms, fees and interest for one hypothetical draw. |
| `16_WORKING_CAPITAL_SIMULATOR.md` | Recalculate each operating scenario against the same baseline. Never add the draw to the operating effect. |
| `17_PEER_BENCHMARK.md` | Explain each exclusion. Show median and gap only with at least three comparable peers for that metric. |
| `18_LEGAL_CONTRACT_REVIEW.md` | Check operative terms, parties, documentary discrepancies and deadlines. Refer material gaps to specialists. |
| `19_RED_TEAM_REVIEW.md` | Challenge evidence, assumptions, existing financing and overlapping flows. Carry every additional hold into 07. |

Recompute after relevant updates. Do not reuse a prior favourable conclusion or remove an unresolved hold by skipping an assessment. If checks cannot be completed, identify the affected figures and questions, withhold them and assign the outstanding review internally.

### Step 5 — Brief, artifact and requested exports

Run 06B and 06 on the same reconciled snapshot. Lead with the brief.

Input: consolidated cockpit data model.

Output: Executive Brief followed by the React / TypeScript / Tailwind artifact, subject to the master’s mode exceptions.

For internal exports apply Agent 20 to the same reviewed snapshot. Show where each assumption, hold and missing control affects the intended reader. Report actual output files only. No result authorises an external action.

## Local checks in a repository checkout

With the dependencies in `requirements.txt` installed, run these commands from the repository root. The first preserves the core 3.2 review. The others use the built-in synthetic case. Choose a fresh private output directory outside the checkout for Office files.

```sh
python3 -m trade_finance < examples/review.json
python3 -m trade_finance.v4 --demo --output json
python3 -m trade_finance.v4 --demo --output html
python3 -m trade_finance.v4 --demo --output office --directory ../new-private-demo
```

JSON and HTML go to standard output. Use `--directory` only for Office. The workbook uses the first operating scenario and the slides compare up to two in input order. Keep the full JSON for other scenarios and detailed controls.

For a real assessment omit `--demo` and provide the four-key input on standard input, for example `python3 -m trade_finance.v4 < ../private/assessment.json`. Use `INTEGRATION.md` for the exact contract. Protect results and console logs. If the command rejects a case, reconcile the inputs before rerunning.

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
