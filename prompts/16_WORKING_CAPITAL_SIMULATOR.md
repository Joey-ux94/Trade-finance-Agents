# WORKING CAPITAL SIMULATOR
# Version 4.0.0

## Purpose

Quantify the cash timing effect of a change in collections, inventory holding or supplier payment days. Compare alternatives against **one unchanged baseline**. Keep operating changes, financing proceeds, recurring costs and reported earnings separate.

Use one reviewed raw Agent 01 working-capital observation. Retain the original filing references, dates, scope, currency, units and quality warnings. Use explicit, labelled scenario assumptions. Never treat a peer gap as a recoverable amount or assume a supplier will accept longer terms. For a requested demonstration use the paired synthetic inputs in `examples/review.json` and `examples/scenarios.json`.

## Configuration

The offline function `trade_finance.scenarios.run_scenarios(working_capital_record, config)` accepts the original observation and a separate configuration. A calculated summary cannot replace the observation. For example, this is a single five-day collection sensitivity on the synthetic case.

```json
{
  "entity_id": "synthetic-group",
  "scope": "consolidated",
  "period_start": "2025-01-01",
  "period_end": "2025-12-31",
  "currency": "EUR",
  "unit": "millions",
  "scenarios": [
    {
      "scenario_id": "earlier-collections",
      "dso_change_days": -5,
      "dio_change_days": 0,
      "dpo_change_days": 0
    }
  ],
  "receivables_finance": null
}
```

- Match the first six fields exactly to the observation. Include both `scenarios` and `receivables_finance`. Use an empty scenario array for a financing-only calculation. Supply the financing terms defined by Agent 15 or use `null` to omit financing.
- Give each scenario a unique `scenario_id` of 1–64 ASCII letters, digits, dots, underscores or hyphens. Include all three signed changes as integer days of up to nine digits. A negative change means fewer days. Zero leaves that component unchanged.
- Reject mismatched periods or scales, missing or unknown keys, duplicate IDs, invalid types, an empty set of calculations and any shift that would make an individual ratio negative. A negative cash conversion cycle is possible. The function raises `ValueError` on invalid input. Correct the configuration before publishing figures. Review plausibility separately.

## Mechanics

Use Agent 01's exact opening/closing averages and matching flows. Divide each flow by the actual calendar days in the reporting period, including both endpoints. Assume constant volumes, prices, exchange rates and business mix. Recalculate each ratio from the original data before applying its signed change.

| Driver | Cash effect in the observation's currency and unit |
|---|---|
| Days sales outstanding (DSO) | − change in collection days × credit sales / period days |
| Days inventory outstanding (DIO) | − change in inventory days × cost of sales / period days |
| Days payable outstanding (DPO) | + change in payment days × credit purchases / period days |

Only use Agent 01's permitted revenue and purchase proxies, clearly labelled. Never replace purchases with cost of sales. If a ratio is unavailable, keep its target and the cash conversion cycle unavailable. If a requested change depends on that ratio, return `null` for its cash effect and for the total. An unchanged leg contributes zero **incremental** cash even when its level is unknown.

Add the three effects **within one scenario**. A positive result indicates potential one-time liquidity release and a negative result indicates additional funding need. The simulated cycle equals target DSO + target DIO − target DPO. Keep full precision until the final outputs and round ties to even. Do not multiply the cycle change by one common daily flow or subtract a change in average balances from closing working capital.

## Output and interpretation

Return `baseline`, `scenarios`, `receivables_finance` and `warnings`. Each scenario retains its ID and changes, plus `dso_days`, `dio_days`, `dpo_days`, `ccc_days`, `receivables_cash_effect`, `inventory_cash_effect`, `payables_cash_effect`, `cash_effect` and `warnings`. Use decimal strings with two places for ratios and six for money or `null` for missing results. Distinguish display precision from the precision of the evidence. Preserve the input assumptions with the results.

Show the base case, assumptions, components and sensitivity side by side. For a manual run apply the same rules and identify the numbers for independent recalculation. Check seasonality, payment contracts, supplier continuity, stock buffers, customer concentration and collection feasibility. Quantify discounts, implementation costs and supplier repercussions separately if supported. Exclude simulations from factual scoring and carry Agent 04's status through every output.

**Synthetic FY2025 comparison.** Collection and inventory days each fall by ten. At EUR 1 million of credit sales and EUR 0.6 million of cost of sales per day, EUR 10 million plus EUR 6 million gives EUR 16 million of potential liquidity release. The cycle falls from 60 to 40 days. In the separate stress case, ten extra collection days, five extra inventory days and five fewer supplier days absorb EUR 15.5 million. The cycle rises to 80 days. Never sum the two cases or add Agent 15's draw against the same invoices.

# END OF AGENT
