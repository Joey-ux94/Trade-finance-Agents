import json
import unittest
from copy import deepcopy
from pathlib import Path

from trade_finance.peers import benchmark


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class PeerTests(unittest.TestCase):
    def setUp(self):
        self.target = json.loads((EXAMPLES / "review.json").read_text())["working_capital"][0]
        self.config = json.loads((EXAMPLES / "peers.json").read_text())
        self.rows = self.config["peers"]
        self.first = self.rows[0]["working_capital"]

    def metrics(self):
        return benchmark(self.target, self.config)["metrics"]

    def test_sample_sizes_medians_and_signed_gaps(self):
        original = deepcopy(self.config)
        result = self.metrics()
        for key, expected in {
            "dso_days": ("50.00", "45.00", "5.00", 3),
            "dio_days": ("60.00", "62.50", "-2.50", 4),
            "dpo_days": ("50.00", "46.00", "4.00", 4),
            "ccc_days": ("60.00", "55.00", "5.00", 3),
        }.items():
            row = result[key]
            self.assertEqual(tuple(row[k] for k in ("target", "median", "gap", "count")), expected)
            self.assertEqual(len(row["peer_ids"]) + len(row["excluded"]), 5)
            self.assertEqual(list(row["peer_values"]), row["peer_ids"])
        self.assertEqual(result["ccc_days"]["excluded"], [
            {"entity_id": "peer-4", "reason": "proxy_mismatch"},
            {"entity_id": "peer-5", "reason": "accounting_standard"},
        ])
        self.assertEqual(self.config, original)

    def test_small_sample_keeps_count_and_withholds_comparison(self):
        for size in (2, 1, 0):
            del self.rows[size:]
            for row in self.metrics().values():
                self.assertEqual(row["count"], size)
                self.assertIsNone(row["median"])
                self.assertIsNone(row["gap"])

    def test_proxy_denominators_must_match_each_leg(self):
        self.target["credit_sales"] = None
        self.first["credit_purchases"] = None
        result = self.metrics()
        self.assertEqual(result["ccc_days"]["peer_ids"], ["peer-4"])
        self.assertTrue(result["ccc_days"]["proxy"])
        self.assertEqual(result["ccc_days"]["proxy_inputs"], ["revenue"])
        self.assertFalse(result["dio_days"]["proxy"])
        self.target["credit_purchases"] = None
        self.assertEqual(self.metrics()["ccc_days"]["count"], 0)

    def test_missing_inputs_affect_only_dependent_ratios(self):
        self.first["inventory_close"] = None
        self.target["purchases"] = self.target["credit_purchases"] = None
        result = self.metrics()
        self.assertEqual(result["dio_days"]["excluded"][0]["reason"], "metric_missing")
        self.assertEqual(result["dso_days"]["count"], 3)
        for name in ("dpo_days", "ccc_days"):
            self.assertIsNone(result[name]["target"])
            self.assertIsNone(result[name]["median"])
            self.assertEqual(result[name]["count"], 0)

    def test_matching_policy_and_basis(self):
        for label in ("accounting_standard", "peer_group", "basis"):
            original = self.rows[0][label]
            self.rows[0][label] = "different"
            self.assertEqual(self.metrics()["dso_days"]["excluded"][0]["reason"], label)
            self.rows[0][label] = original
        self.first.update(currency="USD", unit="units")
        self.assertEqual(self.metrics()["dso_days"]["count"], 3)
        self.first["scope"] = "standalone"
        self.assertEqual(self.metrics()["dso_days"]["excluded"][0]["reason"], "scope")

    def test_comparable_weekly_year_and_cutoff(self):
        self.first.update(period_start="2024-12-29", period_end="2025-12-27")
        self.assertEqual(self.metrics()["dso_days"]["peer_values"]["peer-1"], "34.90")
        self.first["period_start"] = "2025-10-01"
        self.assertEqual(self.metrics()["dio_days"]["excluded"][0]["reason"], "period")
        self.rows[1]["publication_date"] = "2026-04-01"
        self.assertEqual(self.metrics()["dso_days"]["excluded"][1]["reason"], "after_cutoff")

    def test_no_double_count_or_self_comparison(self):
        for duplicate in (self.target, self.rows[1]["working_capital"]):
            self.first["entity_id"] = duplicate["entity_id"].upper()
            with self.assertRaises(ValueError):
                self.metrics()

    def test_reject_malformed_or_inconsistent_benchmark_inputs(self):
        changes = (
            {"as_of_date": "2025-12-31"}, {"as_of_date": "2026-02-29"},
            {"as_of_date": "2999-12-31"}, {"peers": None}, {"median": "99.0"},
            {"target": {**self.config["target"], "entity_id": "someone-else"}},
            {"target": {**self.config["target"], "basis": "unknown"}},
            {"peers": [{**self.rows[0], "publication_date": "2025-01-01"}]},
            {"peers": [{**self.rows[0], "working_capital": {**self.first, "inventory_open": -1}}]},
        )
        for change in changes:
            with self.assertRaises(ValueError):
                benchmark(self.target, {**self.config, **change})
