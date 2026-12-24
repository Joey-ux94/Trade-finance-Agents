import json
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from trade_finance.scenarios import run_scenarios


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        packet = json.loads((EXAMPLES / "review.json").read_text(encoding="utf-8"))
        self.record = packet["working_capital"][0]
        self.config = json.loads((EXAMPLES / "scenarios.json").read_text(encoding="utf-8"))
        self.shifts = self.config["scenarios"][0]
        self.terms = self.config["receivables_finance"]

    def simulate(self):
        return run_scenarios(self.record, self.config)

    def test_independent_cases_do_not_change_the_baseline_or_add_financing(self):
        initial = deepcopy((self.record, self.config))
        result = self.simulate()
        self.assertEqual(initial, (self.record, self.config))
        self.assertEqual(set(result), {"baseline", "scenarios", "receivables_finance", "warnings"})
        self.assertEqual(result["baseline"]["ccc_days"], "60.00")
        improved, stress = result["scenarios"]
        self.assertEqual(improved["dso_days"], "40.00")
        self.assertEqual(improved["dio_days"], "50.00")
        self.assertEqual(improved["dpo_days"], "50.00")
        self.assertEqual(improved["ccc_days"], "40.00")
        self.assertEqual(improved["receivables_cash_effect"], "10.000000")
        self.assertEqual(improved["inventory_cash_effect"], "6.000000")
        self.assertEqual(improved["cash_effect"], "16.000000")
        self.assertEqual(stress["ccc_days"], "80.00")
        self.assertEqual(stress["payables_cash_effect"], "-2.500000")
        self.assertEqual(stress["cash_effect"], "-15.500000")
        self.assertTrue(result["warnings"])
        json.dumps(result, allow_nan=False)
        self.config["receivables_finance"] = None
        self.assertEqual(self.simulate()["scenarios"], result["scenarios"])
        self.assertIsNone(self.simulate()["receivables_finance"])

    def test_unknown_inputs_only_block_dependent_figures(self):
        self.record.update(purchases=None, credit_purchases=None)
        improved, stress = self.simulate()["scenarios"]
        self.assertIsNone(improved["dpo_days"])
        self.assertIsNone(improved["ccc_days"])
        self.assertEqual(improved["cash_effect"], "16.000000")
        self.assertIsNone(stress["cash_effect"])
        self.assertIsNone(stress["payables_cash_effect"])
        self.assertEqual(stress["receivables_cash_effect"], "-10.000000")
        self.assertTrue(stress["warnings"])

    def test_proxy_and_zero_denominator_treatment(self):
        self.record.update(credit_sales=None, credit_purchases=None)
        stress = self.simulate()["scenarios"][1]
        self.assertEqual(stress["cash_effect"], "-15.500000")
        self.assertEqual(sum("proxy" in text for text in stress["warnings"]), 2)
        self.record["credit_sales"] = 0
        self.assertIsNone(self.simulate()["scenarios"][0]["cash_effect"])

    def test_exact_boundary_and_negative_cycle(self):
        self.shifts.update(dso_change_days=-50, dio_change_days=0, dpo_change_days=12)
        row = self.simulate()["scenarios"][0]
        self.assertEqual(row["dso_days"], "0.00")
        self.assertEqual(row["ccc_days"], "-2.00")
        self.assertEqual(row["cash_effect"], "56.000000")
        # An initial DSO just below 50 is displayed as 50.00. A 50-day
        # reduction still overdraws the exact average trade receivables.
        self.record["trade_receivables_open"] = "47.999999"
        with self.assertRaisesRegex(ValueError, "negative target"):
            self.simulate()

    def test_day_basis_independent_of_observation_period(self):
        self.record["period_end"] = self.config["period_end"] = "2025-06-30"
        self.terms["day_basis"] = 365
        result = self.simulate()
        # EUR 584 million of combined period flows × 10 / 181.
        self.assertEqual(result["scenarios"][0]["cash_effect"], "32.265193")
        self.assertEqual(result["receivables_finance"]["interest_cost"], "0.236712")

    def test_advance_interest_and_fee_paid_up_front(self):
        self.config["scenarios"] = []
        self.terms["annual_rate_pct"] = Decimal("6.000")
        self.assertEqual(self.simulate()["receivables_finance"], {
            "eligible_receivables": "39.000000",
            "gross_advance": "24.000000",
            "interest_cost": "0.240000",
            "fee_cost": "0.060000",
            "total_cost": "0.300000",
            "net_proceeds": "23.700000",
            "binding_constraints": ["debtor_headroom"],
            "warnings": [],
        })

    def test_all_binding_caps_and_zero_headroom(self):
        self.terms.update(facility_headroom="31.20", debtor_headroom="31.20")
        draw = self.simulate()["receivables_finance"]
        self.assertEqual(draw["gross_advance"], "31.200000")
        self.assertEqual(draw["binding_constraints"], ["advance_base", "facility_headroom", "debtor_headroom"])
        self.terms["facility_headroom"] = 0
        draw = self.simulate()["receivables_finance"]
        self.assertEqual(draw["binding_constraints"], ["facility_headroom"])
        self.assertEqual(draw["net_proceeds"], "0.000000")

    def test_missing_eligibility_or_limits_are_never_unlimited(self):
        for field in ("eligibility_pct", "advance_pct", "facility_headroom", "debtor_headroom"):
            with self.subTest(field=field):
                config = {**self.config, "receivables_finance": {**self.terms, field: None}}
                draw = run_scenarios(self.record, config)["receivables_finance"]
                self.assertIsNone(draw["gross_advance"])
                self.assertIsNone(draw["net_proceeds"])
                self.assertIn(f"missing {field}", draw["warnings"])
        self.record["trade_receivables_close"] = None
        self.assertIsNone(self.simulate()["receivables_finance"]["eligible_receivables"])

    def test_unknown_fee_or_interest_does_not_imply_free_funding(self):
        for field in ("annual_rate_pct", "fee_pct", "tenor_days", "day_basis"):
            with self.subTest(field=field):
                config = {**self.config, "receivables_finance": {**self.terms, field: None}}
                draw = run_scenarios(self.record, config)["receivables_finance"]
                self.assertEqual(draw["gross_advance"], "24.000000")
                self.assertIsNone(draw["total_cost"])
                self.assertIsNone(draw["net_proceeds"])

    def test_reject_bad_terms(self):
        for changes in (
            {"advance_pct": 101}, {"annual_rate_pct": -1}, {"eligibility_pct": "100.01"},
            {"fee_pct": float("inf")}, {"debtor_headroom": True}, {"facility_headroom": -1},
            {"day_basis": 366}, {"day_basis": "360"}, {"tenor_days": 0},
            {"tenor_days": 1.5}, {"fee_pct": 100}, {"extra": 12},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                run_scenarios(self.record, {**self.config, "receivables_finance": {**self.terms, **changes}})

    def test_reject_mismatched_perimeter_and_malformed_config(self):
        for changes in (
            {"entity_id": "other"}, {"period_start": "2025-02-01"}, {"period_end": "2025-11-30"},
            {"scope": "standalone"}, {"currency": "USD"}, {"unit": "units"}, {"extra": True},
            {"scenarios": {}}, {"scenarios": [self.shifts, self.shifts]},
            {"scenarios": [], "receivables_finance": None}, {"receivables_finance": {}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                run_scenarios(self.record, {**self.config, **changes})
        for changes in (
            {"scenario_id": ""}, {"scenario_id": "1 2"}, {"dso_change_days": -51},
            {"dio_change_days": -61}, {"dpo_change_days": -51}, {"dso_change_days": True},
            {"dio_change_days": 0.5}, {"dpo_change_days": None}, {"extra": True},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                run_scenarios(self.record, {**self.config, "scenarios": [{**self.shifts, **changes}]})
