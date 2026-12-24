"""Run a read-only SEC Company Facts replay. Report only aggregate field coverage."""

import argparse
import json
import os
import stat
from collections import Counter
from decimal import DecimalException
from pathlib import Path

from trade_finance.connector import from_companyfacts
from trade_finance.intake import SEC_BYTES, load_json
from trade_finance.review import review


def _read_export(path):
    """Keep local replay within the same input budget as the portable adapter."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular file")

    def open_regular(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=open_regular) as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > SEC_BYTES:
            raise ValueError("expected a bounded regular export")
        return load_json(handle.read(SEC_BYTES + 1), SEC_BYTES)


def replay(directory, cutoff):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected a local directory")
    files = sorted(directory.glob("CIK[0-9]*.json"))
    if not files:
        raise ValueError("expected local CIK##########.json files")
    totals = Counter()
    fields = ("revenue", "cost_of_sales", "inventory_open", "inventory_close",
              "dso_days", "dio_days", "dpo_days", "ccc_days")
    for path in files:
        facts = _read_export(path)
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
