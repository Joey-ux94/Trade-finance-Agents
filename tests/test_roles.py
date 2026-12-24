"""Adverse and boundary cases for each internal reader of the V4 assessment."""

import json
import unittest

from trade_finance.v4 import assess, demo


class RoleAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.data = demo()
        self.packet = self.data["review"]
        self.record = self.packet["working_capital"][0]
        self.item = self.packet["opportunity_pipeline"][0]
        self.position = self.data["controls"]["positions"][0]

    def profiles(self):
        result = assess(self.data)
        self.assertIs(result["external_action_authorized"], False)
        return result["profiles"]

    def documented_assignment(self):
        """Synthetic case with scoped evidence sufficient for internal review only."""
        sources = self.packet["source_registry"]
        sources.append(dict(sources[0], source_id="T1", origin_id="terms", title="Synthetic agreement"))
        sources.append(dict(sources[0], source_id="R1", origin_id="regulator", title="Synthetic notice",
                            evidence_role="compliance", source_type="Regulatory"))
        self.packet["compliance_findings"].append({
            "opportunity_id": "O1", "finding_id": "F1", "scope": "Entity",
            "compliance_status": "conditional_routine", "source_refs": ["R1"],
            "evidence_basis": "Synthetic check", "limitation": "Scoped public sources",
            "checked_on": self.packet["as_of_date"],
        })
        self.position.update(assumptions_supported=True, already_financed=False, contract={
            "kind": "assignment", "source_id": "T1", "locator": "Article 5",
            "law_and_forum_reviewed": True, "transfer_permitted": True, "notice_addressed": True,
            "perfection_addressed": True, "recourse_reviewed": True, "disputes_or_setoff": False,
        })

    def test_finance_isolates_missing_opening_balance_and_revenue_proxy(self):
        self.assertEqual(self.profiles()["finance"]["change"], "8.000000")
        self.record.update(inventory_open=None, credit_sales=None)
        finance = self.profiles()["finance"]
        self.assertIsNone(finance["opening"])
        self.assertIsNone(finance["change"])
        self.assertEqual(finance["closing"], "65.000000")
        self.assertTrue(any("revenue" in label for label in finance["proxies"]))

    def test_treasurer_does_not_net_funding_or_fill_unknown_payment_days(self):
        self.record.update(purchases=None, credit_purchases=None)
        treasury = self.profiles()["treasurer"]
        self.assertIsNone(treasury["cycle_days"])
        self.assertEqual(treasury["cash_by_scenario"]["improvement"], "16.000000")
        self.assertIsNone(treasury["cash_by_scenario"]["stress"])

    def test_cfo_exposes_hold_and_withholds_net_when_commission_unknown(self):
        self.documented_assignment()
        self.position["already_financed"] = True
        cfo = self.profiles()["cfo"]
        self.assertTrue(cfo["simulation_only"])
        self.assertEqual(cfo["held_receivables_ids"], ["O1"])
        self.assertEqual(cfo["binding"], ["debtor_headroom"])
        self.assertEqual(cfo["net_proceeds"], "23.700000")
        self.data["scenarios"]["receivables_finance"]["fee_pct"] = None
        cfo = self.profiles()["cfo"]
        self.assertIsNone(cfo["net_proceeds"])
        self.assertIsNone(cfo["cost"])

    def test_analyst_traces_republished_figures_to_one_origin(self):
        first, second = self.packet["source_registry"]
        second["origin_id"] = first["origin_id"]
        analyst = self.profiles()["analyst"]
        self.assertEqual(analyst["source_ids"], ["S1"])
        self.assertEqual(analyst["origins"], {"O1": 1})
        self.item["score"] = 5
        with self.assertRaises(ValueError):
            assess(self.data)

    def test_associate_director_suppresses_gap_below_three_matched_peers(self):
        self.assertEqual(self.profiles()["associate_director"]["cycle_gap_days"], "5.00")
        self.data["peers"]["peers"].pop(2)
        profile = self.profiles()["associate_director"]
        self.assertEqual(profile["coverage"]["ccc_days"], 2)
        self.assertIsNone(profile["cycle_gap_days"])
        self.assertEqual(profile["coverage"]["dio_days"], 3)

    def test_director_preserves_global_hold_despite_positive_business_case(self):
        self.documented_assignment()
        self.packet["compliance_findings"].append(dict(
            self.packet["compliance_findings"][0], finding_id="F2", opportunity_id=None,
            compliance_status="not_performed_source_or_tool_unavailable", source_refs=[], checked_on=None,
        ))
        profile = self.profiles()["director"]
        self.assertEqual(profile["holds"], ["O1"])
        self.assertEqual(profile["unresolved_checks"], ["O1"])

    def test_md_removes_held_item_from_shortlist_and_keeps_provisional_score(self):
        self.documented_assignment()
        self.assertEqual(self.profiles()["md"]["internal_review"], ["O1"])
        self.position["assumptions_supported"] = False
        self.item["safest_senior_meeting_wording"] = "Unreviewed script"
        result = assess(self.data)
        self.assertEqual(result["decisions"][0]["priority"], "A")
        self.assertEqual(result["decisions"][0]["disposition"], "hold")
        self.assertEqual(result["profiles"]["md"]["internal_review"], [])
        self.assertEqual(result["profiles"]["md"]["held_count"], 1)
        self.assertNotIn("Unreviewed script", json.dumps(result))

    def test_dg_assigns_legal_and_treasury_issues_to_respective_owners(self):
        self.documented_assignment()
        self.position["contract"].update(transfer_permitted=False, disputes_or_setoff=True)
        profile = self.profiles()["dg"]
        self.assertEqual(profile["owners"], ["Legal", "Treasury"])
        self.assertEqual(profile["findings"], 2)

    def test_ceo_separates_downside_from_incomplete_stress_cases(self):
        self.assertEqual(self.profiles()["ceo"]["worst_modelled_cash"], "-15.500000")
        self.record["cost_of_sales"] = None
        profile = self.profiles()["ceo"]
        self.assertEqual(profile["incomplete_scenarios"], 2)
        self.assertIsNone(profile["worst_modelled_cash"])

    def test_export_manager_holds_late_shipment_and_missing_transport_document(self):
        self.documented_assignment()
        self.item["trade_finance_product"] = "Documentary Trade"
        self.position["contract"] = {
            "kind": "documentary_credit", "source_id": "T1", "locator": "Amendment 2",
            "law_and_forum_reviewed": True, "rules": "UCP 600", "shipment_date": "2026-03-25",
            "latest_shipment_date": "2026-03-24", "presentation_date": "2026-04-02",
            "expiry_date": "2026-04-15", "presentation_days": 10, "presentation_place_confirmed": True,
            "required_documents": ["invoice", "bill of lading"], "available_documents": ["invoice"],
            "discrepancies": [],
        }
        profiles = self.profiles()
        self.assertEqual(profiles["export"]["holds"], ["O1"])
        self.assertCountEqual(profiles["export"]["checks"], ["documents_incomplete", "late_shipment"])
        self.assertEqual(profiles["md"]["internal_review"], [])
        self.assertEqual(profiles["cfo"]["held_receivables_ids"], [])

    def test_inconsistent_scope_or_cutoff_never_reaches_any_reader(self):
        self.data["scenarios"]["scope"] = "standalone"
        with self.assertRaises(ValueError):
            assess(self.data)
        self.data["scenarios"]["scope"] = "consolidated"
        self.data["peers"]["as_of_date"] = "2026-03-30"
        with self.assertRaises(ValueError):
            assess(self.data)
