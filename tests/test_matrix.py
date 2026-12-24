"""Reproducible cross-checks against independent balance and priority tables."""

import json
import unittest
from decimal import Decimal, localcontext
from itertools import product
from pathlib import Path
from random import Random

from trade_finance.review import review
from trade_finance.treasury import calculate_working_capital

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/review.json"


def expected_days(data, balance, denominator):
    start, end = data[balance + "_open"], data[balance + "_close"]
    flow = data[denominator]
    if start is None or end is None or not flow:
        return None
    return Decimal(start + end) / 2 / flow * 365


def expected_balance(data, boundary):
    values = [data[key + "_" + boundary] for key in ("trade_receivables", "inventory", "trade_payables")]
    if None in values:
        return None
    return Decimal(values[0] + values[1] - values[2])


class MatrixTests(unittest.TestCase):
    def test_seeded_financial_observations(self):
        data = json.loads(EXAMPLE.read_text(encoding="utf-8"))["working_capital"][0]
        data.update(credit_sales=None, credit_purchases=None)
        rng = Random(6259)
        with localcontext() as ctx:
            ctx.prec = 90
            for index in range(3000):
                for key in ("inventory_open", "inventory_close", "trade_receivables_open",
                            "trade_receivables_close", "trade_payables_open", "trade_payables_close",
                            "revenue", "purchases", "cost_of_sales"):
                    data[key] = rng.choice([None, 0] + [rng.randrange(1, 10**9) for _ in range(9)])
                actual = calculate_working_capital(data)
                dso = expected_days(data, "trade_receivables", "revenue")
                dio = expected_days(data, "inventory", "cost_of_sales")
                dpo = expected_days(data, "trade_payables", "purchases")
                cycle = None if None in (dso, dio, dpo) else dso + dio - dpo
                before, after = expected_balance(data, "open"), expected_balance(data, "close")
                change = None if None in (before, after) else after - before
                with self.subTest(index=index):
                    for key, value in zip(("dso", "dio", "dpo", "ccc"), (dso, dio, dpo, cycle)):
                        self.assertEqual(actual[key + "_days"], None if value is None else f"{value:.2f}")
                    for key, value in zip(("opening", "closing", "change"), (before, after, change)):
                        expected = None if value is None else f"{value:.6f}"
                        self.assertEqual(actual[key + "_trade_working_capital"], expected)

    def test_630_fit_evidence_and_compliance_combinations(self):
        packet = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        packet.pop("working_capital")
        item = packet["opportunity_pipeline"][0]
        facts = item["evidence_basis"]
        packet["source_registry"].append(dict(packet["source_registry"][0], source_type="Regulatory",
                                              evidence_role="compliance", source_id="R", origin_id="new"))
        priority_by_status = {
            "publicly_blocking_or_prohibited_indicator_identified": ("Blocked", True),
            "requires_compliance_escalation_before_discussion": ("B", True),
            "manual_review_required": ("A", True),
            "not_performed_source_or_tool_unavailable": ("A", True),
            "conditional_jurisdiction": ("A", False),
            "conditional_routine": ("A", False),
            "no_public_red_flag_identified": ("A", False),
        }
        cases = product(range(1, 6), range(3), ("High", "Medium", "Low"), (True, False), priority_by_status)
        for score, count, confidence, material, status in cases:
            item.update(score=score, is_material=material, confidence_level=confidence, evidence_basis=facts[:count])
            packet["compliance_findings"] = [{
                "finding_id": "F", "opportunity_id": "O1", "scope": "Product",
                "checked_on": packet["as_of_date"], "compliance_status": status,
                "source_refs": ["R"], "evidence_basis": "Test", "limitation": "Synthetic",
            }]
            with self.subTest(case=(score, count, confidence, material, status)):
                if ((not count and (score > 3 or confidence == "High"))
                        or (score == 5 and (not material or count != 2))):
                    with self.assertRaises(ValueError):
                        review(packet)
                    continue
                row = review(packet)["decisions"][0]
                cap, held = priority_by_status[status]
                top = cap if count == 2 and material and confidence != "Low" else "B"
                expected = "Blocked" if cap == "Blocked" else ("Drop", "C", "B", top, top)[score - 1]
                self.assertEqual(row["priority"], expected)
                self.assertEqual(row["disposition"] == "hold", held)
