"""Role changes must preserve evidence, missing inputs and pre-screen decisions."""

import unittest
from copy import deepcopy

from trade_finance.bridge import decision_bridge
from trade_finance.report import render
from trade_finance.v4 import assess, demo


class Decisions(unittest.TestCase):
    def setUp(self):
        self.data = demo()
        self.base = self.data["review"]["working_capital"][0]
        self.item = self.data["review"]["opportunity_pipeline"][0]

    def add(self, **facts):
        scope = {k: self.base[k] for k in ("entity_id", "scope", "currency", "unit", "period_start", "period_end")}
        scope["facts"] = {k: {"value": v, "source_id": "S1", "page": 7} for k, v in facts.items()}
        self.data["decision_inputs"] = scope
        return scope

    def test_scoped_signed_cash_and_no_promotion(self):
        old = assess(self.data)
        self.add(reported_wc_cash_effect="-12.123456", operating_cash_flow=100, committed_undrawn=0)
        new = assess(self.data)
        self.assertEqual(new["decisions"], old["decisions"])
        self.assertEqual(new["controls"], old["controls"])
        self.assertFalse(new["decision_bridge"]["external_action_authorized"])
        self.assertFalse(new["external_action_authorized"])
        profiles = new["profiles"]
        self.assertEqual(profiles["associate"], dict(implied_cash="-8.000000", difference="-4.123456"))
        self.assertEqual(profiles["coverage"]["resources"], {"committed_undrawn": "0.000000"})
        self.assertEqual(profiles["ceo"]["adverse_share_of_operating_cash_pct"], "15.50")
        self.assertEqual(profiles["ceo"]["adverse_scenario"], "stress")
        self.assertEqual(profiles["md"]["internal_review"], [])
        self.assertEqual(profiles["director"]["owner_queue"]["Treasury"], ["O1"])
        self.assertIn("[S1, p. 7]", render(new))

    def test_reported_zero_and_missing_trade_payables(self):
        self.add(reported_wc_cash_effect=0)
        self.assertEqual(assess(self.data)["decision_bridge"]["unreconciled_difference"], "8.000000")
        self.data["peers"] = None
        self.base["trade_payables_open"] = None
        result = assess(self.data)
        self.assertEqual(result["profiles"]["associate"], dict(implied_cash=None, difference=None))
        self.assertFalse(result["profiles"]["ceo"]["cycle_available"])
        self.assertIn("Délai fournisseur inconnu", render(result))
        self.assertIn("Cycle complet inconnu", render(result))

    def test_wrong_observation_or_extension_rejected(self):
        scope = self.add(operating_cash_flow=3)
        for key in ("entity_id", "scope", "currency", "unit", "period_start", "period_end", "unknown"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                decision_bridge(self.base, {**scope, key: "different"})
        self.data["extra"] = True
        with self.assertRaises(ValueError):
            assess(self.data)

    def test_complete_source_and_strict_amounts(self):
        for value in (True, None, "1e2", "0.0000001", "--7", -1, 10**18):
            with self.subTest(value=value), self.assertRaises(ValueError):
                decision_bridge(self.base, self.add(cash_equivalents=value))
        for key in ("committed_undrawn", "debt_due_one_year", "unknown"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                decision_bridge(self.base, self.add(**{key: -5}))
        for invalid in ({"source_id": "S2"}, {"page": 0}, {"page": True}, {"page": 100000},
                        {"page": "1"}, {"page": 1.5}, {"unverified": True}):
            scope = self.add(operating_cash_flow=1)
            scope["facts"]["operating_cash_flow"].update(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                decision_bridge(self.base, scope)

    def test_stress_requires_a_loss_complete_cases_and_positive_cash_flow(self):
        for value in (0, -100, "-0.5000"):
            self.add(operating_cash_flow=value)
            self.assertIsNone(assess(self.data)["profiles"]["ceo"]["adverse_share_of_operating_cash_pct"])
        self.add(operating_cash_flow=10)
        self.data["peers"] = None
        self.base.update(credit_purchases=None, purchases=None)
        self.assertEqual(assess(self.data)["profiles"]["ceo"]["incomplete_scenarios"], 1)
        self.assertIsNone(assess(self.data)["profiles"]["ceo"]["adverse_share_of_operating_cash_pct"])
        self.data["scenarios"]["scenarios"].pop()
        self.assertIsNone(assess(self.data)["profiles"]["ceo"]["adverse_share_of_operating_cash_pct"])
        self.assertIn("Délais fournisseurs inchangés par hypothèse", render(assess(self.data)))
        self.data["scenarios"]["scenarios"].clear()
        self.assertIsNone(assess(self.data)["profiles"]["ceo"]["worst_modelled_cash"])

    def test_direct_evidence_only_and_inert_text(self):
        self.data["review"]["source_registry"][1]["evidence_role"] = "context"
        marker = '<b>literal</b>'
        self.item["likely_client_objection"] = marker
        self.item["evidence_basis"][0]["locator"] = marker
        result = assess(self.data)
        file = result["workfiles"][0]
        self.assertEqual([r["source_id"] for r in file["evidence"]], ["S1"])
        for excluded in ("question_to_validate", "safest_senior_meeting_wording", "internal_bank_constraint"):
            self.assertNotIn(excluded, file)
        page = render(result)
        self.assertIn("&lt;b&gt;literal&lt;/b&gt;", page)
        self.assertNotIn(marker, page)

    def test_files_need_registered_sources_and_matching_decisions(self):
        result = assess(self.data)
        for field in ("unknown", "duplicate", "mismatch"):
            test = deepcopy(result)
            file = test["workfiles"][0]
            if field == "unknown":
                file["evidence"][0]["source_id"] = "missing"
            elif field == "duplicate":
                test["workfiles"].append(file)
            else:
                file["opportunity_id"] = "missing"
            with self.subTest(field=field), self.assertRaises(ValueError):
                render(test)

    def test_distinct_workflows_and_supply_tests(self):
        for product, check in (("SCF", "approbation ferme du solde"), ("Guarantees", "pièces d’appel")):
            self.item["trade_finance_product"] = product
            self.data["controls"] = {}
            result = assess(self.data)
            self.assertEqual(len(result["profiles"]), 14)
            self.assertEqual(result["profiles"]["supply_chain"]["products"], {product: ["O1"]})
            self.assertIn(check, render(result))
            self.assertEqual(result["profiles"]["md"]["held_count"], 1)

    def test_no_opportunities_have_no_file_link(self):
        self.data["controls"] = {}
        self.data["review"]["opportunity_pipeline"] = []
        page = render(assess(self.data))
        self.assertNotIn('href="#files"', page)
        self.assertIn("Aucune piste à structurer", page)
