import json
import unittest
from decimal import Decimal

from trade_finance.treasury import calculate_working_capital


def observation(**changes):
    return {
        "entity_id": "group",
        "scope": "consolidated",
        "currency": "EUR",
        "unit": "millions",
        "source_ids": ["S1"],
        "period_start": "2024-01-01",
        "period_end": "2024-12-31",
        "revenue": "915",
        "credit_sales": 732,
        "cost_of_sales": 366,
        "purchases": 732,
        "credit_purchases": 366,
        "trade_receivables_open": "60",
        "trade_receivables_close": "100",
        "inventory_open": 50,
        "inventory_close": 70,
        "trade_payables_open": 150,
        "trade_payables_close": 210,
        **changes,
    }


class WorkingCapitalTests(unittest.TestCase):
    def test_credit_flows_leap_year_and_negative_cycle(self):
        result = calculate_working_capital(observation())
        self.assertEqual(result["period_days"], 366)
        self.assertEqual(result["dso_days"], "40.00")
        self.assertEqual(result["dio_days"], "60.00")
        self.assertEqual(result["dpo_days"], "180.00")
        self.assertEqual(result["ccc_days"], "-80.00")
        self.assertEqual(result["opening_trade_working_capital"], "-40.000000")
        self.assertEqual(result["closing_trade_working_capital"], "-40.000000")
        self.assertEqual(result["change_trade_working_capital"], "0.000000")
        self.assertEqual(result["proxies"], [])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["source_ids"], ["S1"])
        self.assertEqual(result["unit"], "millions")
        json.dumps(result, allow_nan=False)

    def test_unknown_credit_flows_propagate_proxy_labels(self):
        record = observation(credit_sales=None)
        del record["credit_purchases"]
        result = calculate_working_capital(record)
        self.assertEqual(result["dso_days"], "32.00")
        self.assertEqual(result["dpo_days"], "90.00")
        self.assertEqual(result["ccc_days"], "2.00")
        self.assertEqual([s.split(":")[0] for s in result["proxies"]], ["dso_days", "dpo_days", "ccc_days"])

    def test_no_cost_of_sales_fallback_for_purchases(self):
        result = calculate_working_capital(observation(purchases=None, credit_purchases=None))
        self.assertIsNone(result["dpo_days"])
        self.assertIsNone(result["ccc_days"])
        self.assertEqual(result["dio_days"], "60.00")
        self.assertIn("dpo_days: missing purchases", result["warnings"])

    def test_missing_opening_balance_cannot_be_replaced_by_closing(self):
        result = calculate_working_capital(observation(trade_receivables_open=None))
        self.assertIsNone(result["dso_days"])
        self.assertIsNone(result["ccc_days"])
        self.assertEqual(result["closing_trade_working_capital"], "-40.000000")
        self.assertIsNone(result["opening_trade_working_capital"])
        self.assertIsNone(result["change_trade_working_capital"])
        self.assertIn("dso_days: missing trade_receivables_open", result["warnings"])

    def test_missing_closing_balance_blocks_trade_working_capital(self):
        result = calculate_working_capital(observation(inventory_close=None))
        self.assertIsNone(result["closing_trade_working_capital"])
        self.assertIsNone(result["dio_days"])
        self.assertEqual(result["dso_days"], "40.00")

    def test_zero_flows_do_not_trigger_fallback(self):
        result = calculate_working_capital(observation(credit_sales=0, credit_purchases="0", cost_of_sales=0))
        for field in ("dso_days", "dpo_days", "dio_days", "ccc_days"):
            self.assertIsNone(result[field])
        self.assertEqual(result["proxies"], [])
        self.assertIn("dso_days: zero credit_sales", result["warnings"])

    def test_quarter_and_true_zero_balance(self):
        record = observation(period_end="2024-03-31", inventory_open=0, inventory_close=0, credit_sales=91)
        result = calculate_working_capital(record)
        self.assertEqual(result["period_days"], 91)
        self.assertEqual(result["dso_days"], "80.00")
        self.assertEqual(result["dio_days"], "0.00")

    def test_rounding_only_after_cycle_calculation(self):
        # 1/3 + 1/3 - 2/3 = 0. Rounding the components first would give -0.01.
        result = calculate_working_capital(observation(
            period_end="2024-01-01", credit_sales=240, cost_of_sales=180, credit_purchases=270,
        ))
        self.assertEqual(result["dso_days"], "0.33")
        self.assertEqual(result["dio_days"], "0.33")
        self.assertEqual(result["dpo_days"], "0.67")
        self.assertEqual(result["ccc_days"], "0.00")

    def test_ties_round_to_even(self):
        record = observation(
            period_end="2024-01-01", credit_sales=8, cost_of_sales=8,
            trade_receivables_open=1, trade_receivables_close=1, inventory_open=3, inventory_close=3,
        )
        result = calculate_working_capital(record)
        self.assertEqual(result["dso_days"], "0.12")
        self.assertEqual(result["dio_days"], "0.38")

    def test_preserves_decimal_precision_at_large_scale(self):
        result = calculate_working_capital(observation(
            trade_receivables_close="999999999999999999.999999",
            trade_payables_close=Decimal("999999999999999999.999998"),
            inventory_close=0.1,
        ))
        self.assertEqual(result["closing_trade_working_capital"], "0.100001")

    def test_invalid_data_rejected(self):
        for changes in (
            {"period_start": "2024-02-30"}, {"period_end": "2023-12-31"},
            {"period_start": "20240101"}, {"currency": "eur"}, {"unit": "mixed"},
            {"scope": "combined"}, {"entity_id": ""}, {"source_ids": ["S1", "S1"]},
            {"source_ids": []}, {"source_ids": [None]}, {"currency_override": "USD"},
            {"credit_sales": 916}, {"credit_purchases": 733},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                calculate_working_capital(observation(**changes))
        for amount in (True, -1, "1,000", "NaN", float("nan"), float("inf"), {}, "1e25",
                       10**18, Decimal("1e-1000000"), "0.0000001", Decimal("-Infinity")):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                calculate_working_capital(observation(revenue=amount))
        record = observation()
        del record["inventory_open"]
        with self.assertRaisesRegex(ValueError, "inventory_open"):
            calculate_working_capital(record)
