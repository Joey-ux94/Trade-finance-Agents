"""Committee decisions must survive incomplete inputs and never cross audiences."""

import json
import subprocess
import sys
import unittest
from copy import deepcopy
from fractions import Fraction

from trade_finance.committee import brief, demo_case
from trade_finance.committee_view import render_brief
from trade_finance.v4 import demo, assess


class CommitteeTests(unittest.TestCase):
    def setUp(self):
        self.md = demo_case("md")
        self.ceo = demo_case("ceo")

    def test_highest_profit_cannot_overrule_a_hold(self):
        prior = deepcopy(self.md)
        report = brief(self.md, "md")
        self.assertEqual(self.md, prior)
        self.assertEqual(report["ranked_ids"], ["O2"])
        deals = {r["opportunity_id"]: r for r in report["rows"]}
        self.assertEqual(deals["O1"]["status"], "hold")
        self.assertEqual(deals["O1"]["economics"]["economic_profit"], "0.360000")
        self.assertEqual(deals["O3"]["status"], "below_hurdle")
        self.assertEqual(deals["O2"]["economics"]["annual_return_pct"], "20.00")
        self.assertEqual(deals["O2"]["economics"]["break_even_revenue"], "0.400000")
        self.assertNotIn("lot-O2", json.dumps(report))
        self.assertFalse(report["external_action_authorized"])

    def test_ranking_and_ties_are_stable_across_input_orders(self):
        deals = self.md["plan"]["deals"]
        deals[2].update(deals[1], opportunity_id="O3", flow_id="lot-O3")
        deals.reverse()
        self.assertEqual(brief(self.md, "md")["ranked_ids"], ["O2", "O3"])
        deals[0]["revenue"] = 1
        self.assertEqual(brief(self.md, "md")["ranked_ids"], ["O3", "O2"])

    def test_equality_and_missing_charge_do_not_qualify(self):
        deal = self.md["plan"]["deals"][1]
        deal["revenue"] = "0.4"
        self.assertEqual(brief(self.md, "md")["ranked_ids"], [])
        deal.update(revenue="0.5", expected_loss=None)
        result = brief(self.md, "md")
        self.assertEqual(result["ranked_ids"], [])
        self.assertIsNone(result["rows"][0]["economics"]["economic_profit"])

    def test_prorating_uses_common_act_365(self):
        self.md["plan"].update(horizon_days=73)
        cost = brief(self.md, "md")["rows"][0]["economics"]
        self.assertEqual(cost["capital_charge"], "0.030000")
        self.assertEqual(cost["economic_profit"], "0.220000")
        self.assertEqual(cost["annual_return_pct"], "100.00")

    def test_duplicate_flow_or_weak_evidence_kept_out(self):
        slots = self.md["controls"]["positions"]
        slots[1]["flow_id"] = slots[2]["flow_id"].lower()
        with self.assertRaises(ValueError):
            brief(self.md, "md")
        self.md["plan"]["deals"][1]["flow_id"] = slots[1]["flow_id"]
        self.assertEqual(brief(self.md, "md")["ranked_ids"], [])
        slots[1]["flow_id"] = self.md["plan"]["deals"][1]["flow_id"] = "different"
        self.md["review"]["opportunity_pipeline"][1]["evidence_basis"].pop()
        self.assertEqual(brief(self.md, "md")["ranked_ids"], [])

    def test_invalid_inputs_cannot_bypass_limits(self):
        for fields in ({"allocated_capital": 0}, {"expected_loss": -1}, {"funding_cost": True},
                       {"opportunity_id": "O1"}, {"opportunity_id": "O7"}, {"disposition": "ranked"}):
            case = deepcopy(self.md)
            case["plan"]["deals"][1].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                brief(case, "md")

    def test_deferral_works_and_spend_counted_once(self):
        p = brief(self.ceo, "ceo")["plan"]
        self.assertEqual(p["decision"], "consider_deferral")
        self.assertEqual((p["max_spend"], p["max_deferred_spend"]), ("5.000000", "10.000000"))
        stress = p["paths"]["stress_proposed"]
        self.assertEqual(stress["breach_weeks"], [3, 4, 5])
        self.assertEqual((stress["trough_week"], stress["margin"]), (3, "-2.000000"))
        for base in ("base", "stress"):
            raw = p["paths"][base]["weekly_closing_cash"]
            for suffix, week in (("_proposed", 2), ("_deferred", 8)):
                test = p["paths"][base + suffix]["weekly_closing_cash"]
                self.assertEqual([Fraction(a) - Fraction(b) for a, b in zip(raw, test)],
                                 [0] * (week - 1) + [7] * (14 - week))

    def test_opening_and_preexisting_shortfall_suppress_capacity(self):
        for opening in (7, 14):
            self.ceo["plan"]["opening_cash"] = opening
            result = brief(self.ceo, "ceo")["plan"]
            self.assertEqual(result["decision"], "restore_floor")
            self.assertIsNone(result["max_spend"])
            self.assertIsNone(result["max_deferred_spend"])
            if opening == 7:
                self.assertIn(0, result["paths"]["stress"]["breach_weeks"])

    def test_floor_equality_is_permitted_and_both_paths_matter(self):
        for amount, expected in ((5, "within_floor"), ("5.000001", "consider_deferral"), (11, "resize_or_pause")):
            self.ceo["plan"]["proposed_spend"] = amount
            self.assertEqual(brief(self.ceo, "ceo")["plan"]["decision"], expected)
        self.ceo["plan"].update(weekly_net_cash=[1, -12] + [4] * 11, proposed_spend=4)
        self.assertEqual(brief(self.ceo, "ceo")["plan"]["max_spend"], "1.000000")

    def test_invalid_forecast_or_false_confirmation_is_rejected(self):
        for field in ({"minimum_cash_verified": 1}, {"spend_excluded": False}, {"spend_week": 0},
                      {"deferred_week": 2}, {"deferred_week": 14}, {"proposed_spend": -1},
                      {"weekly_net_cash": [1] * 12}, {"stress_weekly_net_cash": [None] * 13},
                      {"stress_weekly_net_cash": [100] * 13}, {"weekly_net_cash": ["--5"] * 13}):
            case = deepcopy(self.ceo)
            case["plan"].update(field)
            with self.subTest(field=field), self.assertRaises(ValueError):
                brief(case, "ceo")

    def test_scope_and_review_date_cannot_drift(self):
        for key in ("entity_id", "scope", "currency", "unit", "period_start", "period_end", "as_of_date"):
            for audience, case in (("md", self.md), ("ceo", self.ceo)):
                changed = deepcopy(case)
                changed["plan"][key] = "incorrect"
                with self.subTest(field=key), self.assertRaises(ValueError):
                    brief(changed, audience)

    def test_corporate_report_never_includes_bank_material(self):
        case = self.ceo
        case["review"]["opportunity_pipeline"][0]["likely_client_objection"] = "SENSITIVE"
        case["review"]["source_registry"][1]["title"] = "SENSITIVE"
        result = brief(case, "ceo")
        for marker in ("SENSITIVE", "Managing Director", "economic_profit", "assumed_annual_income",
                       "funding_cost", "AR-2025-A", "annual_income_per_10bp"):
            self.assertNotIn(marker, json.dumps(result) + render_brief(result))
        case["bank_terms"] = {"O1": {"share_pct": 12, "margin_pct": 1}}
        with self.assertRaises(ValueError):
            brief(case, "ceo")

    def test_no_default_assumptions_or_cross_audience_data(self):
        self.assertIsNone(brief(demo(), "ceo")["plan"])
        self.assertEqual(brief(demo(), "md")["ranked_ids"], [])
        for audience, data in (("ceo", self.md), ("md", self.ceo)):
            with self.assertRaises(ValueError):
                brief(data, audience)
            with self.assertRaises(ValueError):
                assess(data)

    def test_literal_evidence_and_no_external_authority(self):
        self.md["review"]["opportunity_pipeline"][0]["likely_client_objection"] = "<em>literal</em>"
        result = brief(self.md, "md")
        self.assertIn("&lt;em&gt;literal", render_brief(result))
        result["external_action_authorized"] = True
        with self.assertRaises(ValueError):
            render_brief(result)

    def test_cli_with_and_without_plans(self):
        for audience in ("md", "ceo"):
            command = [sys.executable, "-m", "trade_finance.v4", "--output"]
            for mode in (audience, audience + "-json"):
                run = subprocess.run(command + [mode, "--demo"], capture_output=True, check=True)
                self.assertFalse(run.stderr)
                if mode.endswith("-json"):
                    self.assertEqual(json.loads(run.stdout), brief(demo_case(audience), audience))
                else:
                    self.assertIn("Démonstration fictive", run.stdout.decode())
            bad = subprocess.run(command + [audience], input=b'{"plan":{"secret":1}}', capture_output=True)
            self.assertEqual(bad.returncode, 2)
            self.assertFalse(bad.stdout)
            self.assertNotIn(b"secret", bad.stderr)
