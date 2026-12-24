# Contributing to Trade Finance Cockpit Factory

Thank you for trying this framework. The single most valuable thing you can give back is **your experience using it**. Bug reports, real-world friction, feature ideas, and even a one-line "this section was useless for my client" are all welcome.

This document explains how to give feedback, report bugs, propose features, and contribute changes.

---

## 1. Quick ways to contribute (no code required)

### 1.1 Share a usage story (most valuable)

Open a GitHub Issue with the label `feedback` and answer as many of these as you can:

- What was your use case? (sector, client size, country, type of meeting prepared)
- Which run mode did you use? (LIGHT / STANDARD / DEEP)
- Which agent produced the most useful output?
- Which agent produced the least useful output?
- Which artifact section did you actually look at during the client meeting?
- Which artifact section did you ignore?
- Did the model invent data despite the anti-invention rules? Where?
- Did the OSINT layer surface anything materially useful, or only noise?
- Did the anti-overselling controls suppress an opportunity that you knew was real?
- What would have saved you the most time?

### 1.2 Report a bug

Open a GitHub Issue with the label `bug` and include:

- Which agent (file name + version).
- Input (sanitised — do not share confidential client data).
- Expected output.
- Actual output.
- LLM used (model name + version).
- Run mode and depth.

### 1.3 Propose a feature

Open a GitHub Issue with the label `feature-request` and include:

- Problem you are trying to solve.
- Concrete example of when it would help.
- Rough proposed solution (optional).
- Whether you are willing to help test it.

### 1.4 Ask a question

Open a GitHub Issue with the label `question`. Questions about prompting strategy, source routing, or how a specific agent should behave are all welcome.

---

## 2. Structured feedback form (copy-paste into a GitHub Issue)

```markdown
### Context
- Sector:
- Country scope:
- Client type (listed / private / state-owned / PE-backed / subsidiary):
- Run mode (initial / on-demand update / quarterly update):
- Depth (LIGHT / STANDARD / DEEP):
- LLM used:
- Date of run:

### What worked
-

### What did not work
-

### Agent-by-agent feedback
- Data Producer:
- Market Research:
- OSINT Discovery:
- Compliance Pre-Screening:
- Opportunity Detection:
- Artifact Builder:
- Update On-Demand / Quarterly (if applicable):
- Geo-Adaptive Source Routing:

### Sections of the artifact I actually used
-

### Sections of the artifact I ignored
-

### Missing data / sources I wish were covered
-

### Suggested improvements
-

### Would you use it again? Why / why not?
-
```

---

## 3. Code or prompt contributions

If you want to submit a change to a prompt agent, the schema, the runbook, the deployment guide, or any documentation:

1. **Fork** the repository.
2. **Create a feature branch** (`feature/short-description` or `fix/short-description`).
3. **Make your change**. Keep edits scoped and reviewable.
4. **Test on at least one public company** (use a fully public listed group so anyone can reproduce).
5. **Open a Pull Request** with:
   - a short description of the problem solved;
   - a short description of the change;
   - a link to a public test case if relevant;
   - confirmation that you agree to the Contributor Terms below.

### Style and structure rules

- Keep agents modular. Do not merge agents.
- Keep the snake_case convention for JSON outputs in agents 01–05, 13.
- Keep the camelCase convention for the TypeScript schema in 07.
- Do not introduce paid sources.
- Do not introduce client names, real institutions, or non-public material.
- Do not weaken the evidence discipline, the anti-overselling controls, the OSINT separation, or the public-source-only compliance posture.

---

## 4. Contributor Terms (CLA-lite)

By submitting a Pull Request, opening an Issue with proposed text, or otherwise sending content to this repository, **you confirm that**:

1. **You authored the contribution** (or you have the explicit right to submit it).
2. **You grant Joey-ux94** a perpetual, worldwide, non-exclusive, royalty-free, irrevocable licence to use, reproduce, modify, distribute, sublicense, and **relicense** your contribution under any licence chosen by Joey-ux94, including future commercial licences.
3. **You confirm your contribution is original** and does not include material covered by a non-compatible licence.
4. **You confirm the contribution contains no confidential data**, no client data, no internal data from any organisation, and no information you are not authorised to share publicly.
5. **You waive any moral rights** to the extent permitted by applicable law, so Joey-ux94 may evolve, rename, restructure or relicense your contribution without further notice.

This lightweight CLA exists for one reason: **Joey-ux94 wants to keep the option to dual-license the framework commercially in the future**. Without these terms, contributions from third parties could prevent that. By agreeing, you keep the project flexible for everyone.

If you cannot or do not wish to agree to these terms, you are still welcome to:

- open Issues with feedback, bug reports, or feature ideas (text in Issues is treated as suggestion only, not as a code contribution);
- fork the repository under the existing licence and maintain your own derivative for noncommercial use.

---

## 5. Code of conduct

Be civil. Disagree on substance, not on people. No marketing pitches, no link-spam, no recruitment, no confidential data dumps. Issues that share confidential information from a real organisation will be closed and deleted.

---

## 6. Where to start

If you are looking for a low-effort high-value contribution:

- **Test the framework on one fully public listed company** in a sector that is not yet well covered, and open a `feedback` Issue with the structured form above.
- **Propose a new source** for the geo-adaptive router (free, public, legally accessible) with a short note on access method (API / RSS / open data / scrape friendliness).
- **Suggest a missing artifact section** that would have made a real client meeting easier.

Thank you.

## 7. Check a change locally

Use Python 3.10+ and install the dependencies from `requirements.txt` in a virtual environment. From the repository root run

```sh
python3 -m unittest discover -s tests
python3 scripts/build_skill.py
```

The tests cover financial indicators, missing data, compliance decisions, prompt examples, contract validation and the isolated script inside the ZIP. Keep every regression fixture synthetic. For a dashboard change, run `python3 scripts/test_demo.py` with Playwright and Chromium installed. Exercise the scenarios in [INTEGRATION.md](INTEGRATION.md) on your target agent and distinguish manual observations from automated checks.
