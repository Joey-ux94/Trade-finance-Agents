import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.replay_public import replay
from trade_finance.connector import from_companyfacts
from trade_finance.review import review


FORM = "0000000001-25-000001"
OLD = "0000000001-24-000009"
CUTOFF = "2025-02-15"


def row(value, end="2024-12-31", **changes):
    return {"filed": "2025-02-14", "form": "10-K", "fp": "FY", "accn": FORM,
            "val": value, "end": end, **changes}


def series(*entries):
    return {"units": {"USD": list(entries)}}


def synthetic():
    return {"cik": 1, "facts": {"us-gaap": {
        "Revenues": series(
            row(366, start="2024-01-01"), row(222, "2023-12-31", start="2023-01-01"),
            row(88, start="2024-10-01"), row(999, start="2024-01-01", form="10-Q", fp="Q4")),
        "CostOfRevenue": series(row(183, start="2024-01-01")),
        "InventoryNet": series(row(10, "2023-12-31"), row(20)),
        "AccountsReceivableNetCurrent": series(row(50)),
        "AccountsPayableCurrent": series(row(35)),
    }}}


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.document = synthetic()
        self.facts = self.document["facts"]["us-gaap"]

    def stage(self, **options):
        return from_companyfacts(self.document, CUTOFF, **options)

    def test_year_to_review_with_auditable_mapping_and_holds(self):
        original = deepcopy(self.document)
        result = self.stage(collection_date="2025-02-15")
        self.assertEqual(self.document, original)
        self.assertTrue(result["requires_review"])
        record = result["working_capital"][0]
        self.assertEqual(record["entity_id"], "CIK0000000001")
        self.assertEqual(record["revenue"], "366.000000")
        self.assertIsNone(record["trade_receivables_close"])
        self.assertIsNone(record["trade_payables_close"])
        self.assertIsNone(record["purchases"])
        self.assertEqual(result["source_registry"][0]["origin_id"], FORM)
        held = [item["field"] for item in result["evidence"] if not item["applied"]]
        self.assertCountEqual(held, ["trade_payables_close", "trade_receivables_close"])
        self.assertTrue(all(FORM in item["locator"] for item in result["evidence"]))
        checked = review({
            "as_of_date": CUTOFF, "schema_version": "1.0", "source_policy": "free_only_strict",
            "working_capital": [record], "source_registry": result["source_registry"],
            "compliance_findings": [], "opportunity_pipeline": [],
        })
        metrics = checked["working_capital"][0]
        self.assertEqual(metrics["period_days"], 366)
        self.assertEqual(metrics["dio_days"], "30.00")
        for name in ("dso_days", "dpo_days", "ccc_days"):
            self.assertIsNone(metrics[name])
        self.assertFalse(checked["external_action_authorized"])

    def test_conflicting_totals_stay_missing_and_duplicates_are_not_summed(self):
        self.facts["RevenueFromContractWithCustomerExcludingAssessedTax"] = series(
            row(360, start="2024-01-01"))
        self.facts["InventoryNet"]["units"]["USD"].append(row(20))
        result = self.stage()
        record = result["working_capital"][0]
        self.assertIsNone(record["revenue"])
        self.assertEqual(record["inventory_close"], "20.000000")
        self.assertTrue(any("conflicting" in warning for warning in result["warnings"]))

    def test_accept_explicit_trade_tag_and_preserve_zero(self):
        self.facts["AccountsPayableTradeCurrent"] = series(row(0))
        result = self.stage()
        self.assertEqual(result["working_capital"][0]["trade_payables_close"], "0.000000")
        self.assertNotIn("us-gaap:AccountsPayableCurrent", [i["concept"] for i in result["evidence"]])

    def test_never_mix_currencies_filing_vintages_or_interim_periods(self):
        self.facts["InventoryNet"] = series(
            row(21, "2023-12-31", filed="2024-02-06", accn=OLD),
            row(24, "2023-12-30"), row(19, start="2024-01-01"),
            row(99, filed="2026-02-01", accn="0000000001-26-000003"),
        )
        self.facts["InventoryNet"]["units"]["EUR"] = [row(90)]
        record = self.stage()["working_capital"][0]
        self.assertIsNone(record["inventory_open"])
        self.assertIsNone(record["inventory_close"])

    def test_no_silent_fallback_to_an_old_filing(self):
        other = "0000000001-25-000002"
        for form in ("10-K/A", "10-K"):
            self.facts["Assets"] = series(row(2, filed="2025-02-15", accn=other, form=form))
            with self.assertRaises(ValueError):
                self.stage()
            self.assertTrue(any("later" in text for text in self.stage(accession=FORM)["warnings"]))
        with self.assertRaises(ValueError):
            self.stage(accession=OLD)

    def test_bad_period_or_accession_metadata(self):
        for bad in (row(100, start="2024-01-02"), row(100, start="2024-01-01", filed="2025-02-13")):
            self.facts["Revenues"]["units"]["USD"].append(bad)
            with self.assertRaises(ValueError):
                self.stage()
            self.facts["Revenues"]["units"]["USD"].pop()
        self.facts["Revenues"] = series(row(100, start="2024-10-01"))
        with self.assertRaises(ValueError):
            self.stage()

    def test_bad_amounts_metadata_and_dates(self):
        for value in (None, -1, True, "1e2", "1.0000001"):
            self.facts["InventoryNet"] = series(row(value))
            with self.assertRaises(ValueError):
                self.stage()
        for invalid in (None, {"cik": 1, "facts": {"ifrs-full": {}}}, dict(synthetic(), cik=True),
                        dict(synthetic(), cik="0"), dict(synthetic(), cik="1/")):
            with self.assertRaises(ValueError):
                from_companyfacts(invalid, CUTOFF)
        for cutoff in ("2025-01-01", "2025-02-29", "2999-12-31", None):
            with self.assertRaises(ValueError):
                from_companyfacts(synthetic(), cutoff)
        with self.assertRaises(ValueError):
            from_companyfacts(synthetic(), CUTOFF, collection_date="2025-01-01")

    def test_aggregate_replay_validates_cik_and_has_no_company_data(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "CIK0000000001.json"
            path.write_text(json.dumps(self.document))
            report = replay(root, CUTOFF)
            self.assertEqual(report["issuers"], 1)
            self.assertEqual(report["available"]["dio_days"], 1)
            self.assertNotIn("CIK", json.dumps(report))
            path.rename(root / "CIK0000000002.json")
            with self.assertRaises(ValueError):
                replay(root, CUTOFF)
