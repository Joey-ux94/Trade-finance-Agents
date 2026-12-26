# Trade Finance Cockpit Factory

A sector-agnostic agent skill and prompt framework that turns public corporate documents into a structured, sourced and navigable **Trade Finance intelligence cockpit**, rendered as an interactive React / TypeScript / Tailwind artifact.

Built for senior transaction-banking professionals preparing client meetings, account plans, RFPs or sector reviews.

---

## Run a V4 review

The optional V4 engine produces a French dashboard, editable Excel model, six PowerPoint slides and a JSON assessment from one reviewed observation. Fourteen role views cover treasury, finance, the CFO, the banking team from Analyst through Managing Director, relationship coverage, supply chain, general management, the CEO and export operations.

Each internal opportunity file pairs direct evidence and its locator with a possible objection, the parties to verify, the missing documents and the teams reviewing holds. Optional [cash flow facts](INTEGRATION.md#v4-in-a-local-checkout) help reconcile movements in receivables, stocks and payables with the reported cash effect. An unexplained difference calls for review.

Two decision boards open the report. The **Managing Director** sees which file deserves the team first, the published balance at stake, the annual income for each 0.10% of margin, the first owner to unblock it and when to stop. The **CEO and General Manager** see what is left after investment, acquisitions, stakes in other companies and shareholders, the value of one day of collection, and each trade-off in days. Neither board can release a hold.

From a checkout with the dependencies below, run the fictitious case in a **new private folder**.

```sh
python3 -m trade_finance.v4 --demo --output bundle --directory ../cockpit-trial
```

Open `cockpit.html` in that folder. Switch from Treasury to CFO, then inspect the controls and the peer exclusions. Ten fewer collection days and ten fewer inventory days would release **EUR 16m** at constant volumes. The adverse case absorbs **EUR 15.5m**. The hypothetical advance nets **EUR 23.7m** after costs and remains on hold. Never add the draw to the operating cash effect.

The [integration guide](INTEGRATION.md) covers real inputs, the offline SEC adapter and the isolated script interfaces. The [French guide](DOCUMENTATION.md) explains the business assumptions. For legal or documentary review, supply structured, public terms and involve qualified professionals.

For a review limited to supplied filings, the [local exposure view](INTEGRATION.md#local-exposure-view) supports an explicitly provisional map with outbound links disabled. The standard review retains its independent search requirements.

## Separate committee briefs

The full cockpit and slide deck are internal bank material. Use the dedicated outputs to prepare separate reviews. These commands produce local, script-free HTML with fictional assumptions. Use a new private directory and file names.

```sh
umask 077
python3 -m trade_finance.v4 --demo --output md > ../bank-demo.html
python3 -m trade_finance.v4 --demo --output ceo > ../company-demo.html
```

The **Managing Director** compares risk-adjusted contribution, capital cost and break-even revenue. The highest-profit example stays on hold. The **CEO and DG** see when liquidity would breach the approved minimum under stress, what a delay changes and how much could be spent under the model. The same assessment without a plan retains missing information. See [inputs and limits](INTEGRATION.md#committee-briefs).

## Try the skill

Start with the [French interactive demo](examples/demo.html) (download and open locally), the [sample executive brief](examples/brief-fr.md) or the [French walkthrough](DOCUMENTATION.md). They use a fictitious group. Move the collection-days slider to see how payment timing affects liquidity. Notice why the leading financing idea stays on hold.

- **Agent users** can load [SKILL.md](SKILL.md) with its supporting files in a compatible host. For a local project, place the extracted skill under `.agents/skills/trade-finance-cockpit/` for Codex or `.claude/skills/trade-finance-cockpit/` for Claude Code. Cursor also supports project skills in `.cursor/skills/`. Follow the host’s permissions and check that it discovers the skill. No provider key is needed for document review.
- **Developers** can run the optional [offline checks](INTEGRATION.md) with Python 3.10+. The checker validates a defined subset of agent outputs and recomputes treasury indicators. Language model output still needs human review.
- **Creators** can build one portable ZIP with `python3 scripts/build_skill.py`. See the [Agensi preparation guide](MARKETPLACE.md) for tool permissions, distribution rights and publication steps. This repository grants no commercial distribution permission.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m trade_finance < examples/review.json
.venv/bin/python -m trade_finance.v4 --demo
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/build_skill.py
```

Optional browser tests require Playwright and Chromium. Run `python3 scripts/test_demo.py` for the original interactive demo at nine viewport widths and `python3 -m scripts.test_cockpit` for all fourteen roles, scenarios, holds and evidence navigation at eleven viewport widths. Both tests serve only the selected HTML document in an offline browser without starting a web server.

Read [SECURITY.md](SECURITY.md) before connecting an agent. The host enforces isolation, tool permissions and spending approvals. The Python engine performs local checks and cannot grant permission to act. Skill release 4.1.0 preserves the v1.0 input contract and V4.0 result version.

The example returns a 60-day cash conversion cycle and a provisional priority A on hold. Keep private workspaces outside the repository. No optional comparison or paid service runs in these commands.

## What this is

A modular chain of specialised prompt agents (orchestrator, data producer, market research, OSINT discovery, compliance pre-screening, opportunity detection, artifact builder, update agents, workspace manager, source router) designed to run on Claude or any equivalent LLM that supports artifact rendering.

The framework converts public sources (annual reports, universal registration documents, integrated reports, investor presentations, sustainability reports, public filings, press releases, free macro and trade data) into **two deliverables built from the same consolidated data model**:

1. an **Executive Brief** — a plain-language Markdown summary readable in under 5 minutes (the essentials in 30 seconds, top opportunities with explained scores, key risks with severity markers, data-quality snapshot, client questions, full legend);
2. a **navigable artifact** that includes:

- Executive dashboard with confidence and evidence labels
- Business areas with financial and supply chain context
- Trade Finance heatmap (SCF, receivables, guarantees, documentary trade, inventory, ESG-linked, FX)
- Opportunity pipeline with anti-overselling controls
- Iran / Middle East scenario cockpit
- Geopolitical and regulatory watch
- OSINT discovery and warning panel
- Compliance pre-screening (public-source only — **not** a clearance)
- Legal entity mapping with comparability warnings
- Data quality cockpit, missing data tracker, inference register
- Source library with reliability and freshness flags
- Banker action plan (before / during / after meeting)

---

## What this is NOT

This framework supports research and preparation. It is explicitly not:

- a compliance clearance tool
- a sanctions / KYC / AML / export control screening tool
- a credit decision tool
- a substitute for any internal bank process
- an investment advice tool
- a paid-data / terminal-data substitute

The core review uses **free public sources only**. On Agensi, a separate comparison against vendor data is optional, requires explicit approval of the quoted cost and never enters the core calculations or scoring. Any output must be reviewed by qualified professionals before any commercial, financial, compliance or legal use.

---

## Status

This repository contains **no client data**, no proprietary data, no internal data from any institution, and no commercial information specific to any organisation. It is a personal open methodology released for the community under a noncommercial licence.

---

## Repository layout

```
prompts/
  00_MASTER_ORCHESTRATOR.md
  00_USER_ENTRYPOINT.md
  01_DATA_PRODUCER_AGENT.md
  02_MARKET_RESEARCH_AGENT.md
  03_OSINT_DISCOVERY_WARNING_AGENT.md
  04_COMPLIANCE_PRE_SCREENING_AGENT.md
  05_TRADE_FINANCE_OPPORTUNITY_AGENT.md
  06_ARTIFACT_BUILDER_AGENT.md
  06B_EXECUTIVE_BRIEF_AGENT.md
  07_CONSOLIDATED_DATA_MODEL_SCHEMA.md
  08_RUNBOOK.md
  09_DEPLOYMENT_HOWTO.md
  10_UPDATE_ON_DEMAND_AGENT.md
  11_UPDATE_QUARTERLY_AGENT.md
  12_CLIENT_WORKSPACE_MANAGER_AGENT.md
  13_GEO_ADAPTIVE_SOURCE_ROUTING_AGENT.md
  14_REPOSITORY_MANAGER_AGENT.md
  15_FINANCIAL_OPPORTUNITY_SIZING.md
  16_WORKING_CAPITAL_SIMULATOR.md
  17_PEER_BENCHMARK.md
  18_LEGAL_CONTRACT_REVIEW.md
  19_RED_TEAM_REVIEW.md
  20_EXECUTIVE_EXPORT.md
  21_FINANCIAL_DATA_CONNECTOR.md
  22_EXPOSURE_NETWORK_AGENT.md
SKILL.md
trade_finance/       Offline reviews, analytics, controls and rendering
templates/           Native Office templates for the checkout
schemas/             Input contracts
scripts/             Packaging, demo checks and public replay
examples/            Synthetic sample, dashboard and brief
tests/               Automated checks
INTEGRATION.md
MARKETPLACE.md
DOCUMENTATION.md
CONTRIBUTING.md
LICENSE
README.md
```

---

## Quick start

1. Read `prompts/09_DEPLOYMENT_HOWTO.md` for setup with Claude (Projects + Artifacts).
2. Read `prompts/08_RUNBOOK.md` for the recommended agent execution sequence.
3. Read `prompts/00_USER_ENTRYPOINT.md` as the non-technical front-door prompt.
4. Upload all `prompts/*.md` files as Claude Project knowledge.
5. Paste the project instruction provided in `prompts/09_DEPLOYMENT_HOWTO.md` §4.
6. Open a chat in the project, upload a public annual report or URD, and ask:

```
Generate a Trade Finance cockpit for [COMPANY NAME].
Country scope: [COUNTRIES or "infer from documents"]
Depth: STANDARD
Language: English
Source policy: free_only_strict
```

The model orchestrates the agent chain and returns the plain-language Executive Brief followed by a complete React / TypeScript / Tailwind artifact.

---

## Operating principles

- **Readable first**: each normal run delivers a plain-language Executive Brief before the artifact — scores always shown with their label (`4/5 — Strong`), figures with unit/currency/year, tables sorted most-important-first, no unexplained abbreviations, and a legend explaining every convention. Explicit brief-only or JSON-only requests return just that deliverable.
- **Evidence discipline**: every data point is labelled Published, Filed, Third-party, Inference, Proxy, Not publicly disclosed, or Not performed.
- **No invention**: missing data is flagged, never fabricated.
- **Anti-overselling**: every opportunity carries evidence basis, limitation, likely client objection, internal bank constraint, and a "safest senior meeting wording".
- **OSINT separation**: weak public signals are visibly tagged and never silently promoted to verified facts.
- **Public-source compliance posture**: pre-screening only, with a clear warning that internal Compliance, Sanctions, KYC, AML, Export Control and Credit processes remain required.
- **Geo-adaptive routing**: sources are activated only for countries and corridors with evidenced footprint, to keep the perimeter realistic.

---

## License

This work is licensed under the **PolyForm Noncommercial License 1.0.0**.

You are free to use, share, modify, and build upon this framework for **any noncommercial purpose** — including personal study, hobby projects, academic research, teaching at non-profit institutions, individual evaluation with no anticipated commercial application, and use by charitable, educational, public-research, or governmental organisations.

You may **not** use this framework for commercial purposes without obtaining a separate commercial licence from Joey-ux94.

Examples of **commercial purposes** include:

- inclusion in paid consulting, advisory, audit, or research deliverables charged to clients;
- internal productisation within a commercial financial institution beyond personal evaluation;
- redistribution as part of a paid product, training, certification, course, or publication;
- integration into a SaaS, PaaS, or any hosted offering that generates direct or indirect revenue.

For commercial licensing inquiries, open a GitHub Issue with the label `commercial-license` or contact Joey-ux94 directly.

Full text: see [LICENSE](./LICENSE) — official source: <https://polyformproject.org/licenses/noncommercial/1.0.0/>

---

## I want your feedback

This project is shared in the spirit of open methodology. **The single most valuable thing you can give back is your experience using it.**

If you try the framework, please:

1. **Open a GitHub Issue** with the label `feedback`, `feature-request`, `bug` or `question`.
2. Or fill the structured feedback form in [CONTRIBUTING.md](./CONTRIBUTING.md).
3. Or share by email / LinkedIn DM if you'd rather stay private.

**Specifically useful feedback:**

- Which agent produced the most useful / least useful output for your client?
- Which mandatory section in the artifact did you actually look at during a client meeting?
- Which section did you ignore?
- What public data source should be added to the geo-adaptive router?
- Where did the model invent data despite the anti-invention rules?
- Where did the anti-overselling controls produce false negatives (real opportunities suppressed)?
- Did the OSINT layer surface anything materially useful, or only noise?
- What integration (Notion export, Excel export, PDF export, API, Make.com blueprint) would you want?

---

## Roadmap (open for input)

Non-prioritised list of candidate features. Use GitHub Issues to vote or propose.

- Multi-language artifact (FR / DE / ES / AR / JP)
- Sector-specific overlays (commodities, automotive, pharma, FMCG, defence, semiconductors)
- Direct Notion export agent
- Direct Excel / PowerPoint export agent
- Slack / Teams notification when a quarterly update is ready
- API mode (cockpit-as-a-service via Anthropic API)
- Local on-prem deployment guide
- Broader public-company benchmarks for model-generated outputs
- "Devil's advocate" agent that explicitly tries to break the opportunity pipeline
- Comparative cockpit (compare two clients side by side for portfolio reviews)

---

## Disclaimer

This framework is provided "as is", without any warranty. Outputs depend entirely on the quality of public sources, the underlying LLM, and the reviewer's expertise. Joey-ux94 accepts no liability for any commercial, financial, compliance, regulatory, reputational or legal consequence arising from the use of this framework.
