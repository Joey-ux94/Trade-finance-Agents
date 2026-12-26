# Internal reporting templates

These are source templates with literal field markers and synthetic values. To obtain usable reports, run `python3 -m trade_finance.v4 --demo --output bundle --directory ../new-output`. The output contains no macros or external data links. The templates stay outside the hosted text-only skill.

The local binder in `trade_finance/office.py` maps reviewed fields into the four slides and the first worksheet. It then adds the two senior decision slides from the fourth layout, without changing the template. Keep each `{{field}}` token in one text run. The workbook uses these editable inputs.

| Cells | Values |
|---|---|
| C7:D9 | Opening and closing trade receivables, inventories and trade payables |
| G7:G9 | Credit sales, cost of sales, credit purchases or explicitly identified fallbacks |
| E12, G12 | First and last reporting dates |
| D16:D18 | Changes in collection, storage and payment days for the first scenario |
| C23, E23, G23 | Eligibility fraction, advance fraction, remaining facility limit |
| C24, E24, G24 | Annual interest fraction, upfront fee fraction, remaining debtor limit |
| C25, E25 | Tenor and year basis in days |

Preserve the formula cells and input types. Changing a blue cell is a sensitivity exercise. The status, source references and terms of the checked case remain a snapshot. Reconcile changes in the original inputs and rerun validation before reliance. After editing a template, run `python3 -m unittest discover -s tests -p test_v4.py` and inspect the resulting documents, including a case with missing terms.

Only reviewed templates of up to 1,000,000 bytes are accepted. Before changing the pinned SHA-256 values in `trade_finance/office.py`, review the archive contents, relationships, formulas and embedded metadata. Reject active content, external references, links to private files and personal data. Submit the template and its updated digest together for code review. A failed integrity check is a reason to restore a verified checkout.
