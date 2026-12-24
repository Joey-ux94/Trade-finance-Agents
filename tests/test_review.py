import json
import unittest
from copy import deepcopy
from pathlib import Path

from trade_finance.review import review


EXAMPLE = json.loads((Path(__file__).resolve().parents[1] / "examples/review.json").read_text())
BLOCK = "publicly_blocking_or_prohibited_indicator_identified"
ESCALATE = "requires_compliance_escalation_before_discussion"
MANUAL = "manual_review_required"
MISSING = "not_performed_source_or_tool_unavailable"
JURISDICTION = "conditional_jurisdiction"
ROUTINE = "conditional_routine"
NO_FLAG = "no_public_red_flag_identified"


def finding(status, opportunity="O1", **changes):
    return {
        "finding_id": "F1", "opportunity_id": opportunity, "scope": "Entity",
        "checked_on": EXAMPLE["as_of_date"], "compliance_status": status,
        "source_refs": ["R1"], "evidence_basis": "Synthetic regulator notice",
        "limitation": "Public records only", **changes,
    }


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.packet = deepcopy(EXAMPLE)
        self.item = self.packet["opportunity_pipeline"][0]
        self.sources = self.packet["source_registry"]
        self.regulator = dict(self.sources[0], source_id="R1", origin_id="regulator",
                              source_type="Regulatory", evidence_role="compliance",
                              title="Synthetic regulator notice")
        self.sources.append(self.regulator)

    def decisions(self, *findings):
        result = review(dict(self.packet, compliance_findings=list(findings)))
        self.assertIs(result["external_action_authorized"], False)
        self.assertIn("not a formal compliance clearance", result["compliance_disclaimer"])
        return {row["opportunity_id"]: row for row in result["decisions"]}

    def test_example_working_capital_and_missing_check(self):
        result = review(deepcopy(EXAMPLE))
        self.assertEqual(result["working_capital"][0]["ccc_days"], "60.00")
        self.assertEqual(result["working_capital"][0]["closing_trade_working_capital"], "65.000000")
        decision = result["decisions"][0]
        self.assertEqual(decision["compliance_status"], MISSING)
        self.assertTrue(decision["missing_check"])
        self.assertEqual(decision["disposition"], "hold")

    def test_empty_pipeline_needs_no_placeholder_opportunity(self):
        self.packet.update(source_registry=[], opportunity_pipeline=[])
        del self.packet["working_capital"]
        self.assertEqual(self.decisions(), {})

    def test_each_status_changes_discussion_independently_of_score(self):
        for status, priority, disposition in (
            (BLOCK, "Blocked", "hold"), (ESCALATE, "B", "hold"),
            (MANUAL, "A", "hold"), (MISSING, "A", "hold"),
            (JURISDICTION, "A", "human_review"), (ROUTINE, "A", "human_review"),
            (NO_FLAG, "A", "human_review"),
        ):
            with self.subTest(status=status):
                row = self.decisions(finding(status))["O1"]
                self.assertEqual(row["compliance_status"], status)
                self.assertEqual((row["priority"], row["disposition"]), (priority, disposition))
                self.assertEqual(row["missing_check"], status == MISSING)

    def test_local_and_global_precedence_is_order_independent(self):
        self.packet["opportunity_pipeline"].append(dict(self.item, opportunity_id="O2"))
        global_check = finding(JURISDICTION, None, finding_id="F2")
        for checks in ([finding(BLOCK), global_check], [global_check, finding(BLOCK)]):
            rows = self.decisions(*checks)
            self.assertEqual(rows["O1"]["compliance_status"], BLOCK)
            self.assertEqual(rows["O2"]["compliance_status"], MISSING)
        rows = self.decisions(finding(ROUTINE), global_check)
        self.assertEqual(rows["O1"]["compliance_status"], JURISDICTION)
        rows = self.decisions(finding(NO_FLAG), finding(ESCALATE, None, finding_id="F2"))
        self.assertEqual(rows["O1"]["compliance_status"], ESCALATE)
        self.assertEqual(rows["O2"]["compliance_status"], ESCALATE)
        self.assertTrue(rows["O2"]["missing_check"])

    def test_unavailable_check_cannot_erase_manual_hold(self):
        row = self.decisions(finding(MANUAL), finding(
            MISSING, finding_id="F2", checked_on=None, source_refs=[]))["O1"]
        self.assertEqual(row["compliance_status"], MANUAL)
        self.assertTrue(row["missing_check"])

    def test_reject_unsubstantiated_or_invalid_findings(self):
        for check in (
            finding(NO_FLAG, checked_on="2026-03-30"), finding(ROUTINE, source_refs=["S1"]),
            finding(JURISDICTION, source_refs=[]), finding(BLOCK, checked_on=None),
            finding(BLOCK, source_refs=["S2"]), finding(MANUAL, checked_on="2026-04-01"),
            finding(ESCALATE, source_refs=["unknown"]), finding(MANUAL, "unknown"),
            finding("approved"),
        ):
            with self.subTest(check=check), self.assertRaises(ValueError):
                self.decisions(check)
        with self.assertRaises(ValueError):
            self.decisions(finding(MANUAL), finding(NO_FLAG))

    def test_regulatory_source_must_be_current_and_collected_in_this_run(self):
        for change in ({"freshness": "Stale"}, {"collection_date": "2026-03-30"},
                       {"source_type": "Press"}, {"evidence_role": "context"}):
            self.sources[-1] = {**self.regulator, **change}
            for status in (NO_FLAG, BLOCK):
                with self.subTest(change=change, status=status), self.assertRaises(ValueError):
                    self.decisions(finding(status))

    def test_past_check_can_retain_a_block_but_cannot_release_it(self):
        prior = "2026-03-30"
        self.regulator["collection_date"] = prior
        row = self.decisions(finding(BLOCK, checked_on=prior))["O1"]
        self.assertEqual(row["disposition"], "hold")
        with self.assertRaises(ValueError):
            self.decisions(finding(NO_FLAG, checked_on=prior))

    def test_score_bands_and_escalation_never_promoting_lower_priority(self):
        for score, priority, disposition in (
            (1, "Drop", "drop"), (2, "C", "monitor"), (3, "B", "human_review"),
            (4, "A", "human_review"), (5, "A", "human_review"),
        ):
            with self.subTest(score=score):
                self.item["score"] = score
                row = self.decisions(finding(ROUTINE))["O1"]
                self.assertEqual((row["priority"], row["disposition"]), (priority, disposition))
                escalated = self.decisions(finding(ESCALATE))["O1"]
                self.assertEqual(escalated["priority"], "B" if priority == "A" else priority)

    def test_independent_origins_and_materiality(self):
        self.item["confidence_level"] = "Low"
        self.assertEqual(self.decisions()["O1"]["priority"], "B")
        self.item.update(confidence_level="High", is_material=False, score=5)
        with self.assertRaises(ValueError):
            self.decisions()
        self.item["is_material"] = True
        self.sources[1]["origin_id"] = self.sources[0]["origin_id"]
        with self.assertRaises(ValueError):
            self.decisions()
        self.item["score"] = 4
        row = self.decisions()["O1"]
        self.assertEqual((row["independent_origins"], row["priority"]), (1, "B"))

    def test_weak_evidence_and_osint_never_suffice(self):
        fact = self.item["evidence_basis"][1]
        self.item["evidence_basis"] = [fact]
        source = self.sources[1]
        for change in ({"freshness": "Stale"}, {"evidence_role": "context"},
                       {"source_type": "Inference"}, {"evidence_role": "osint"}):
            self.sources[1] = {**source, **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.decisions()
        self.sources[1] = source
        fact["evidence_status"] = "Proxy"
        with self.assertRaises(ValueError):
            self.decisions()
        self.item["score"] = 3
        self.assertEqual(self.decisions()["O1"]["independent_origins"], 0)
        self.item["osint_support_only"] = True
        with self.assertRaises(ValueError):
            self.decisions()
        self.item.update(osint_support_only=False, confidence_level="High")
        with self.assertRaises(ValueError):
            self.decisions()

    def test_invalid_packet_cannot_return_partial_results(self):
        for key, value in (
            ("source_registry", self.sources + [self.sources[0]]),
            ("opportunity_pipeline", [self.item, self.item]),
            ("working_capital", self.packet["working_capital"] * 2),
            ("as_of_date", "2999-01-01"), ("as_of_date", "2026-02-29"),
            ("source_policy", "paid"), ("external_action_authorized", True),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                review({**self.packet, key: value})

    def test_invalid_chronology_and_restricted_sources(self):
        source = self.sources[0]
        for change in ({"publication_date": "2026-04-01"}, {"collection_date": "2026-01-01"},
                       {"collection_date": "2999-01-01"}, {"legal_status_estimate": "Restricted"}):
            self.sources[0] = {**source, **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.decisions()

    def test_retrospective_collection_requires_dated_publication_before_cutoff(self):
        self.packet["as_of_date"] = "2026-03-15"
        self.assertEqual(self.decisions()["O1"]["independent_origins"], 2)
        for date in (None, "2026-03-16"):
            self.sources[1]["publication_date"] = date
            with self.subTest(date=date), self.assertRaises(ValueError):
                self.decisions()

    def test_dangling_evidence_and_missing_anti_overselling_fields(self):
        for change in ({"score": 6}, {"score": True}, {"question_to_validate": " "},
                       {"evidence_basis": [dict(self.item["evidence_basis"][0], source_id="unknown")]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(dict(self.packet, opportunity_pipeline=[{**self.item, **change}]))

    def test_working_capital_needs_direct_sources_and_a_completed_period(self):
        record = self.packet["working_capital"][0]
        for change in ({"source_ids": ["unknown"]}, {"source_ids": ["R1"]},
                       {"period_end": "2026-04-01"}, {"currency": "eur"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(dict(self.packet, working_capital=[{**record, **change}]))
        self.sources[0]["publication_date"] = "2025-03-01"
        with self.assertRaises(ValueError):
            self.decisions()
        record["source_ids"].append("S2")
        self.assertEqual(review(self.packet)["working_capital"][0]["ccc_days"], "60.00")
