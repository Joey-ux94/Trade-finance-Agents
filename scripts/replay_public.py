"""Run a read-only SEC Company Facts replay. Report only aggregate field coverage."""

import argparse
import json
from collections import Counter
from decimal import DecimalException
from pathlib import Path

from trade_finance.connector import from_companyfacts
from trade_finance.review import _invalid_constant, _numeric, _unique_pairs, review


def replay(directory, cutoff):
    files = sorted(directory.glob("CIK[0-9]*.json"))
    if not files:
        raise ValueError("expected local CIK##########.json files")
    totals = Counter()
    fields = ("revenue", "cost_of_sales", "inventory_open", "inventory_close",
              "dso_days", "dio_days", "dpo_days", "ccc_days")
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise ValueError("expected a regular file")
        with path.open(encoding="utf-8") as handle:
            facts = json.load(handle, object_pairs_hook=_unique_pairs, parse_float=_numeric,
                              parse_constant=_invalid_constant)
        staged = from_companyfacts(facts, cutoff)
        record = staged["working_capital"][0]
        if path.stem != record["entity_id"]:
            raise ValueError("filename must match the padded issuer CIK")
        checked = review({
            "schema_version": "1.0", "as_of_date": cutoff, "source_policy": "free_only_strict",
            "source_registry": staged["source_registry"], "working_capital": [record],
            "opportunity_pipeline": [], "compliance_findings": [],
        })
        combined = {**record, **checked["working_capital"][0]}
        for field in fields:
            totals[field] += int(combined[field] is not None)
    return {"as_of_date": cutoff, "issuers": len(files), "available": dict(totals)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(replay(args.directory, args.as_of), sort_keys=True))
    except (ValueError, OSError, RecursionError, DecimalException, OverflowError):
        parser.exit(2, "Check the cut-off and local Company Facts files. No result.\n")
