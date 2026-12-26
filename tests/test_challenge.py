import json
import unittest
from copy import deepcopy
from pathlib import Path

from trade_finance.challenge import challenge
from trade_finance.review import review


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
BASE = {"source_id": "T1", "locator": "Annex 1", "law_and_forum_reviewed": True}
ASSIGNMENT = dict(BASE, kind="assignment", transfer_permitted=True, notice_addressed=True,
                  perfection_addressed=True, recourse_reviewed=True, disputes_or_setoff=False)
PRESENTATION = dict(BASE, presentation_date="2026-04-01", expiry_date="2026-04-15",
                    presentation_place_confirmed=True, discrepancies=[])
CREDIT = dict(PRESENTATION, kind="documentary_credit", rules="UCP 600",
              shipment_date="2026-03-22", latest_shipment_date="2026-03-22", presentation_days=10,
              required_documents=["invoice", "bill of lading"],
              available_documents=["Invoice", "Bill  of Lading"])
GUARANTEE = dict(PRESENTATION, kind="guarantee", rules="URDG 758", independent_undertaking=True,
                 automatic_extension=False, demand_terms_reviewed=True,
                 required_documents=["demand"], available_documents=["demand"])


class ChallengeTests(unittest.TestCase):
    def setUp(self):
        self.packet = json.loads((EXAMPLES / "review.json").read_text())
        self.item = self.packet["opportunity_pipeline"][0]
        sources = self.packet["source_registry"]
        sources.append(dict(sources[0], source_id="T1", origin_id="terms", title="Synthetic agreement"))
        sources.append(dict(sources[0], source_id="R1", origin_id="regulator", title="Synthetic list",
                            source_type="Regulatory", evidence_role="compliance"))
        self.packet["compliance_findings"].append({
            "opportunity_id": "O1", "finding_id": "F1", "scope": "Entity",
            "compliance_status": "conditional_routine", "source_refs": ["R1"],
            "evidence_basis": "Synthetic check", "limitation": "Scoped public sources",
            "checked_on": self.packet["as_of_date"],
        })
        self.row = {"opportunity_id": "O1", "flow_id": "Pool-1", "assumptions_supported": True,
                    "already_financed": False, "contract": deepcopy(ASSIGNMENT)}
        self.config = {"positions": [self.row]}

    def check(self):
        return challenge(self.packet, review(self.packet), self.config)

    def codes(self):
        return {f["code"] for f in self.check()["findings"]}

    def test_challenge_rechecks_target_freshness_after_review(self):
        checked = review(self.packet)
        self.packet["source_registry"][0]["publication_date"] = "2020-02-01"
        with self.assertRaisesRegex(ValueError, "freshness"):
            challenge(self.packet, checked, self.config)

    def test_example_and_absent_controls_preserve_prior_hold(self):
        self.packet["compliance_findings"] = []
        self.config = json.loads((EXAMPLES / "controls.json").read_text())
        result = self.check()
        self.assertEqual(result["held_opportunity_ids"], ["O1"])
        self.assertEqual(result["additional_held_opportunity_ids"], [])
        self.assertIn("contract_evidence", self.codes())
        self.config = {}
        self.assertEqual(self.codes(), {"controls_missing", "compliance_hold"})

    def test_complete_checklists_do_not_authorise_actions_or_mutate_inputs(self):
        for product, terms in (("Receivables Finance", ASSIGNMENT), ("Documentary Trade", CREDIT),
                               ("Guarantees", GUARANTEE)):
            self.item["trade_finance_product"] = product
            self.row["contract"] = deepcopy(terms)
            before = deepcopy((self.packet, self.config))
            result = self.check()
            self.assertEqual(result["findings"], [])
            self.assertIs(result["external_action_authorized"], False)
            self.assertEqual((self.packet, self.config), before)

    def test_assignment_risks_add_a_hold_without_altering_compliance(self):
        self.row["contract"].update(transfer_permitted=None, notice_addressed=False,
                                    disputes_or_setoff=True, law_and_forum_reviewed=False)
        self.assertEqual(self.codes(), {"transfer_review", "priority_review", "dilution_review", "law_and_forum"})
        self.assertEqual(self.check()["additional_held_opportunity_ids"], ["O1"])
        self.assertEqual(review(self.packet)["decisions"][0]["disposition"], "human_review")

    def test_public_regulator_notice_cannot_substitute_for_contract(self):
        self.row["contract"]["source_id"] = "R1"
        self.assertEqual(self.codes(), {"contract_evidence"})
        self.row["contract"]["source_id"] = "T1"
        self.packet["source_registry"][2]["freshness"] = "Stale"
        self.assertEqual(self.codes(), {"contract_evidence"})

    def test_latest_shipment_expiry_and_window_are_independent(self):
        self.item["trade_finance_product"] = "Documentary Trade"
        for change, error in (
            ({"latest_shipment_date": "2026-03-21"}, "late_shipment"),
            ({"presentation_days": 9}, "presentation_window"),
            ({"presentation_date": "2026-03-21"}, "presentation_window"),
            ({"expiry_date": "2026-03-31"}, "expiry_review"),
            ({"expiry_date": "2026-04-01"}, "expiry_boundary"),
            ({"presentation_days": None}, "shipment_terms_missing"),
            ({"presentation_date": None}, "dates_missing"),
        ):
            with self.subTest(change=change):
                self.row["contract"] = {**CREDIT, **change}
                self.assertIn(error, self.codes())

    def test_incomplete_documents_and_open_discrepancies(self):
        self.item["trade_finance_product"] = "Documentary Trade"
        self.row["contract"] = dict(CREDIT, available_documents=["invoice"], discrepancies=["private label"],
                                    presentation_place_confirmed=None)
        self.assertEqual(self.codes(), {"documents_incomplete", "discrepancies_open", "place_unverified"})
        self.assertNotIn("private label", json.dumps(self.check()))
        self.row["contract"]["discrepancies"] = None
        self.assertIn("discrepancies_open", self.codes())

    def test_guarantee_requires_operative_rules_demand_and_extension_review(self):
        self.item["trade_finance_product"] = "Guarantees"
        self.row["contract"] = dict(GUARANTEE, rules=None, demand_terms_reviewed=False,
                                    automatic_extension=True, expiry_date="2026-03-20")
        self.assertEqual(self.codes(), {"rules_review", "demand_review", "extension_review", "expiry_review"})

    def test_overlapping_flows_hold_both_alternatives(self):
        self.packet["opportunity_pipeline"].append(dict(self.item, opportunity_id="O2"))
        self.config["positions"].append(dict(self.row, opportunity_id="O2", flow_id="pool-1"))
        result = self.check()
        self.assertEqual(result["held_opportunity_ids"], ["O1", "O2"])
        self.assertEqual(result["additional_held_opportunity_ids"], ["O1"])
        self.assertEqual(sum(f["code"] == "overlapping_flow" for f in result["findings"]), 2)

    def test_unsupported_products_and_uncertain_funding_require_review(self):
        self.item["trade_finance_product"] = "Other"
        self.row.update(flow_id=None, assumptions_supported=False, already_financed=True, contract=None)
        self.assertEqual(self.codes(), {"manual_instrument", "flow_unknown", "unsupported_assumptions", "funding_overlap"})
        self.row["contract"] = ASSIGNMENT
        self.assertIn("manual_instrument", self.codes())

    def test_attestation_alone_never_establishes_direct_support(self):
        self.item.update(score=3, evidence_basis=[])
        self.assertEqual(self.codes(), {"unsupported_assumptions"})
        self.item["evidence_basis"] = [{"source_id": "S1", "locator": "p.1", "data_point": "Balance",
                                        "evidence_status": "Filed"}]
        self.assertEqual(self.codes(), {"limited_corroboration"})
        self.assertEqual(self.check()["held_opportunity_ids"], [])

    def test_malformed_dates_documents_flags_and_controls(self):
        for change in ({"shipment_date": "2026-02-29"}, {"expiry_date": "20260401"},
                       {"presentation_days": True}, {"presentation_days": -1},
                       {"required_documents": "invoice"}, {"available_documents": ["A", "a"]},
                       {"law_and_forum_reviewed": 1}, {"locator": " "}, {"source_id": "absent"},
                       {"kind": "unknown"}, {"transfer_permitted": True}):
            self.row["contract"] = {**CREDIT, **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check()
        self.row["contract"] = ASSIGNMENT
        for rows in ([self.row, self.row], [dict(self.row, opportunity_id="absent")],
                     [dict(self.row, flow_id="a\n")], [dict(self.row, already_financed="false")],
                     [dict(self.row, extra=True)], None):
            self.config["positions"] = rows
            with self.assertRaises(ValueError):
                self.check()

    def test_reject_mismatched_or_contradictory_review(self):
        result = review(self.packet)
        for change in ({"as_of_date": "2026-02-01"}, {"external_action_authorized": True},
                       {"decisions": []}, {"decisions": [dict(result["decisions"][0], missing_check=True)]}):
            with self.assertRaises(ValueError):
                challenge(self.packet, {**result, **change}, self.config)
