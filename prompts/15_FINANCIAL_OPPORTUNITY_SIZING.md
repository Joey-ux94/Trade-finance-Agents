# FINANCIAL OPPORTUNITY SIZING
# Version 4.0.0

## Purpose

Estimate how much of a disclosed trade balance could support a **single hypothetical receivables advance** and the cost of that draw. Keep the calculation separate from Agent 16's operating scenarios. Preserve Agent 04's holds and Agent 05's evidence tests. A simulation provides no new evidence of demand, bankability or approval.

Use the reviewed Agent 01 observation, the relevant Agent 05 issue and the `receivables_finance` object in Agent 16's configuration. Use only public sources permitted by `free_only_strict` and explicit hypothetical assumptions. Identify the source, date and locator for each reported amount. Label assumptions with their origin and keep the original configuration alongside the calculation. Never import the demonstration terms into a real case.

## Determine what can be sized

1. Start with **closing trade receivables** for the matched entity, period, currency and scale. Exclude non-trade assets. Do not assume a group can pledge every subsidiary's invoices.
2. Establish a single eligible share after overdue and disputed items, rebates, credit notes, offsets, prior sales, pledges, legal restrictions and other exclusions. Remove each invoice at most once. Reconcile overlapping exclusions before using a percentage. If only gross balances are known, leave eligibility unknown or present a clearly requested sensitivity.
3. Determine the funded share of that eligible face value. Check available facility capacity after existing drawdowns and the usable debtor caps on this specific invoice pool. An unused limit on one buyer cannot offset a shortfall on another. Require pre-allocated debtor headroom where relevant.
4. Identify term, pricing convention, recourse, reserves and fees. Verify tenor against remaining invoice maturity. Flag legal assignment, debtor notification, perfection, concentration, accounting derecognition, covenant and liquidity implications for specialist review. Model only the terms below.

## Inputs

Use `null` for the entire `receivables_finance` object to omit financing. Otherwise provide exactly these eight keys. An unknown value is `null`. Zero is an explicit assumption.

| Field | Convention |
|---|---|
| `eligibility_pct` | Share of closing trade receivables remaining after exclusions |
| `advance_pct` | Share of eligible invoices funded before the two caps |
| `facility_headroom` | Remaining facility amount available for this draw |
| `debtor_headroom` | Aggregate capacity usable on this pool after respecting each debtor's limit |
| `annual_rate_pct` | Simple annual rate for this tenor, including the assumed spread |
| `fee_pct` | One-off fee as a percentage of the gross advance |
| `tenor_days` | Positive integer number of actual days, up to nine digits |
| `day_basis` | Integer 360 or 365 for Actual/360 or Actual/365 Fixed |

All percentages use percentage points from 0 to 100 inclusive. For example, 6 means 6%. Use nonnegative limits in the observation's currency and unit. Rates and amounts accept JSON numbers or plain decimal strings with up to 18 integer and six fractional digits. Reject invalid fields, ranges, negative amounts, unsupported bases, non-finite values, booleans, or upfront charges exceeding the gross draw. Retrieve corrected terms instead of silently replacing a missing rate, fee or limit.

## Calculation and reporting

Apply these steps with exact arithmetic, rounding only the displayed results. Use `run_scenarios` as described by Agent 16 where available.

| Output | Calculation |
|---|---|
| `eligible_receivables` | Closing trade receivables × eligibility / 100 |
| `gross_advance` | Minimum of eligible receivables × advance / 100, facility headroom and debtor headroom |
| `binding_constraints` | All minima, labelled `advance_base`, `facility_headroom` or `debtor_headroom` |
| `interest_cost` | Gross advance × annual rate / 100 × actual tenor days / day basis |
| `fee_cost` | Gross advance × one-off fee / 100 |
| `total_cost` | Interest + fee for this draw |
| `net_proceeds` | Gross advance less total cost, assuming both charges deducted up front |

Return amounts as six-decimal strings in the input unit or `null` when an input to the figure is unknown. List missing terms under `warnings`. Preserve a supported gross amount when only pricing is incomplete. Do not turn the cost of a single draw into annual savings or quantify tax, protection, servicing, accounting or credit effects without evidence. No other fees, taxes or compounding are modelled. Other products and alternative facilities require separate evidence and an appropriate model. Never add two structures against the same exposure.

**Synthetic FY2025 example.** EUR 52 million × 75% gives EUR 39 million of assumed eligible invoices. At 80%, the advance base is EUR 31.2 million. Facility and debtor headrooms of EUR 25 million and EUR 24 million cap the draw at EUR 24 million. A 60-day tenor at 6% Actual/360 costs EUR 240,000 in interest. The 0.25% fee adds EUR 60,000. Net upfront proceeds are EUR 23.7 million. The assumed eligible share and pricing remain unverified. The case stays on internal hold.

# END OF AGENT
