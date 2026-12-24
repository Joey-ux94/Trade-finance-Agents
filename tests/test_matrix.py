"""Reproducible cross-checks against independent balance and priority tables."""

import json
import unittest
from decimal import Decimal, localcontext
from itertools import product
from pathlib import Path
from random import Random

from trade_finance.review import review
from trade_finance.scenarios import run_scenarios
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
    def test_1000_independent_draw_and_cash_reconciliations(self):
        record = json.loads(EXAMPLE.read_text(encoding="utf-8"))["working_capital"][0]
        config = json.loads(EXAMPLE.with_name("scenarios.json").read_text(encoding="utf-8"))
        changes = config["scenarios"][0]
        config["scenarios"] = [changes]
        terms = config["receivables_finance"]
        rng = Random(541290)
        with localcontext() as ctx:
            ctx.prec = 70
            for index in range(1000):
                sales, cost, purchases = (rng.randint(100, 500) for _ in range(3))
                record.update(credit_sales=sales, revenue=sales + 10, cost_of_sales=cost,
                              credit_purchases=purchases, purchases=purchases + 5)
                customer, stock, supplier = (rng.randint(-15, 15) for _ in range(3))
                changes.update(dso_change_days=customer, dio_change_days=stock, dpo_change_days=supplier)
                terms.update(eligibility_pct=rng.randint(0, 100), advance_pct=rng.randint(0, 100),
                             facility_headroom=rng.randint(0, 35), debtor_headroom=rng.randint(0, 40),
                             annual_rate_pct=rng.randint(0, 15), fee_pct=rng.randint(0, 5),
                             tenor_days=rng.randint(1, 180), day_basis=rng.choice((360, 365)))
                result = run_scenarios(record, config)
                case, draw = result["scenarios"][0], result["receivables_finance"]
                effect = Decimal(supplier * purchases - customer * sales - stock * cost) / 365
                available = Decimal(52 * terms["eligibility_pct"] * terms["advance_pct"]) / 10_000
                gross = min(available, Decimal(terms["facility_headroom"]), Decimal(terms["debtor_headroom"]))
                basis = terms["day_basis"]
                deduction = gross * (terms["fee_pct"] * basis + terms["annual_rate_pct"] * terms["tenor_days"])
                cost_total = deduction / (100 * basis)
                with self.subTest(index=index):
                    self.assertEqual(case["cash_effect"], f"{effect:.6f}")
                    self.assertEqual(draw["gross_advance"], f"{gross:.6f}")
                    self.assertEqual(draw["total_cost"], f"{cost_total:.6f}")
                    self.assertEqual(draw["net_proceeds"], f"{gross - cost_total:.6f}")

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
