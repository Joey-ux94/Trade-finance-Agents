# PEER BENCHMARK
# Version 4.0.0

## Purpose

Compare a reviewed Agent 01 observation with a defensible subset of Agent 02's peers. Explain whether differences in collection, inventory and supplier payment days warrant investigation. A peer gap alone cannot support a sales recommendation, a cash target or an increase in Agent 05's score.

## Inputs and comparability

Use `trade_finance.peers.benchmark(working_capital_record, config)` with a raw observation and a separate configuration as shown in `examples/peers.json`. Set the entire peers section to `null` in the assessment to skip the comparison.

- Set `as_of_date` to the review cut-off. The `target` profile has the observation's `entity_id` and the four fields below. Each element of `peers` has the same four fields and a complete raw `working_capital` observation in place of `entity_id`.
- `publication_date` is the latest publication date of the underlying inputs, including any restatement used. Check the target date against the latest dated source linked to the selected working capital record. Set all dates in YYYY-MM-DD. Preserve source IDs, exact locators, original amounts, units and evidence of comparability in the private case record.
- `accounting_standard` records the reporting framework. `peer_group` identifies a comparable business mix, scale, geography and role in the supply chain. `basis` identifies a reviewed set of policies for trade balances, tax treatment, gross or net receivables, inventory valuation, supplier finance and receivables sales. Use matching labels only after verifying these assumptions. Use codes of up to 64 ASCII letters, digits, dots, underscores or hyphens starting with a letter or digit. The calculator checks equality of the codes. It cannot confirm the underlying judgements.
- Where a basis is unknown, leave the issuer out and explain the gap. Use one observation per independent group. Never include the target, its subsidiaries, duplicate listings or alternate names as separate peers. Reject invalid dates, malformed data and duplicate IDs. An empty peer list is valid.

## Method

1. Recompute the four day ratios using Agent 01. Compare days only. Currencies and scales can differ between issuers if consistent within each observation.
2. Exclude later publications, unequal consolidation scopes, different profile codes and misaligned periods. Require matching dates, allowing up to seven calendar days' difference in start date, end date and length when both periods span 364–371 days. Review seasonality separately.
3. Compare each metric on its own complete sample. For days sales outstanding (DSO) distinguish credit sales from the revenue proxy. For days payable outstanding (DPO) distinguish credit purchases from purchases. For the cash conversion cycle (CCC) match both choices. Days inventory outstanding (DIO) uses cost of sales. Never fill a missing purchase figure from cost of sales.
4. Report the target, eligible issuer IDs and values, exclusion reasons, proxy inputs and count per metric. With at least three eligible peers, report the unweighted median of their two-decimal indicators and the signed gap (target minus median). Average the two central observations for even samples. Round the median and gap separately to two decimals, ties to even. Otherwise leave both `null`. The CCC median uses individual cycles, never a combination of component medians.

In the synthetic FY2025 example, three eligible peers have collection periods of 35, 45 and 55 days. A fourth uses a revenue proxy and a fifth reports under a different accounting standard. The target of 50 days is 5 days above the median. Review disputed invoices, payment terms and seasonality before attributing that difference to a collection problem.

# END OF AGENT
