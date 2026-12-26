"""Check the four V4 runners with only their own text and the Python standard library."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.build_skill import build
from trade_finance.bridge import decision_bridge
from trade_finance.challenge import challenge
from trade_finance.connector import from_companyfacts
from trade_finance.direction import direction_view
from trade_finance.peers import benchmark
from trade_finance.review import review
from trade_finance.scenarios import run_scenarios
from trade_finance.steering import simulate_plan, _SCOPE


TOOLS = {
    "decision_bridge": decision_bridge, "simulate": run_scenarios, "benchmark": benchmark, "challenge": challenge,
    "companyfacts": from_companyfacts, "direction": direction_view, "steering": simulate_plan,
}


def companyfacts_input():
    row = {
        "start": "2025-01-01", "end": "2025-12-31", "val": 800000,
        "form": "10-K", "fp": "FY", "accn": "0000000011-26-000001", "filed": "2026-01-31",
    }
    return {
        "companyfacts": {"cik": 11, "facts": {"us-gaap": {"Revenues": {"units": {"USD": [row]}}}}},
        "as_of_date": "2026-02-01", "collection_date": "2026-02-01",
    }


class PortableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as directory:
            archive = Path(directory) / "skill.zip"
            build(archive)
            with ZipFile(archive) as package:
                cls.runners = {key: package.read(f"scripts/{key}.py") for key in TOOLS}
                cls.fixtures = {key: json.loads(package.read(f"examples/{key}.json"))
                                for key in ("review", "peers", "scenarios", "controls", "decision-inputs", "plan-md", "plan-ceo")}

    def invoke(self, name, payload, *, invalid=False):
        with TemporaryDirectory() as directory:
            script = Path(directory) / "single.py"
            script.write_bytes(self.runners[name])
            run = subprocess.run([sys.executable, "-I", "-S", str(script)], cwd=directory,
                                 capture_output=True, input=payload, timeout=15)
            self.assertEqual(run.stderr, b"")
            self.assertEqual(run.returncode, 2 if invalid else 0)
            self.assertEqual(list(Path(directory).iterdir()), [script])
            result = json.loads(run.stdout)
            if invalid:
                self.assertEqual(set(result), {"valid", "error"})
                self.assertIs(result["valid"], False)
                self.assertNotIn("secret-value", result["error"])
            return result

    def test_isolated_runners_match_library_on_packaged_examples(self):
        packet = self.fixtures["review"]
        record = packet["working_capital"][0]
        requests = {
            "steering": {"audience": "ceo", "perimeter": {k: self.fixtures["plan-ceo"][k] for k in _SCOPE},
                         "plan": self.fixtures["plan-ceo"]},
            "decision_bridge": {"working_capital_record": record},
            "direction": {"working_capital_record": record, "decision_inputs": self.fixtures["decision-inputs"],
                          "opportunities": [{"opportunity_id": "O1", "product": "Receivables Finance", "priority": "A",
                                             "disposition": "hold", "reservations": [{"owner": "Legal", "severity": "hold"}]}]},
            "benchmark": {"working_capital_record": record, "config": self.fixtures["peers"]},
            "simulate": {"working_capital_record": record, "config": self.fixtures["scenarios"]},
            "challenge": {"packet": packet, "review_result": review(packet), "config": self.fixtures["controls"]},
            "companyfacts": companyfacts_input(),
        }
        for name, function in TOOLS.items():
            with self.subTest(name=name):
                args = requests[name]
                self.assertLess(len(self.runners[name]), 20_000)
                self.assertEqual(self.invoke(name, json.dumps(args).encode()), function(**args))

    def test_standalone_economics_is_calculation_only(self):
        plan = self.fixtures["plan-md"]
        request = {"audience": "md", "perimeter": {k: plan[k] for k in _SCOPE}, "plan": plan}
        response = self.invoke("steering", json.dumps(request).encode())
        self.assertEqual(response, simulate_plan(**request))
        self.assertNotIn("ranked_ids", response["simulation"])
        self.assertFalse(response["external_action_authorized"])
        request["plan"] = dict(plan, currency="secret-value")
        self.invoke("steering", json.dumps(request).encode(), invalid=True)

    def test_challenge_rechecks_source_date_in_isolation(self):
        packet = json.loads(json.dumps(self.fixtures["review"]))
        args = {"packet": packet, "review_result": review(packet), "config": self.fixtures["controls"]}
        packet["source_registry"][0]["publication_date"] = "2020-02-01"
        self.invoke("challenge", json.dumps(args).encode(), invalid=True)

    def test_stale_hold_cannot_be_removed_by_changing_review_result(self):
        packet = self.fixtures["review"]
        result = review(packet)
        result["decisions"][0].update(compliance_status="conditional_routine", missing_check=False,
                                      disposition="human_review")
        args = {"packet": packet, "review_result": result, "config": self.fixtures["controls"]}
        self.invoke("challenge", json.dumps(args).encode(), invalid=True)

    def test_monitor_decision_cannot_be_promoted_in_transit(self):
        packet = json.loads(json.dumps(self.fixtures["review"]))
        packet["opportunity_pipeline"][0]["score"] = 2
        packet["source_registry"].append(dict(
            packet["source_registry"][0], source_id="R", origin_id="regulator",
            source_type="Regulatory", evidence_role="compliance"))
        packet["compliance_findings"] = [{
            "finding_id": "F", "opportunity_id": "O1", "scope": "Product",
            "checked_on": packet["as_of_date"], "compliance_status": "conditional_routine",
            "source_refs": ["R"], "evidence_basis": "Test", "limitation": "Synthetic",
        }]
        result = review(packet)
        self.assertEqual(result["decisions"][0]["disposition"], "monitor")
        args = {"packet": packet, "review_result": result, "config": self.fixtures["controls"]}
        self.invoke("challenge", json.dumps(args).encode())
        result["decisions"][0]["disposition"] = "human_review"
        self.invoke("challenge", json.dumps(args).encode(), invalid=True)

    def test_precise_decimal_numbers_and_large_companyfacts(self):
        request = companyfacts_input()
        request["companyfacts"]["entityName"] = "a" * 2_100_000
        payload = json.dumps(request).encode().replace(b"800000", b"123456789012345.000001")
        result = self.invoke("companyfacts", payload)
        self.assertEqual(result["working_capital"][0]["revenue"], "123456789012345.000001")
        self.invoke("benchmark", payload, invalid=True)

    def test_duplicate_nested_keys_are_refused_even_in_otherwise_valid_input(self):
        payload = json.dumps(companyfacts_input()).encode()
        duplicate = payload.replace(b'"cik": 11', b'"cik": 10, "cik": 11')
        self.invoke("companyfacts", duplicate, invalid=True)

    def test_malformed_input_is_rejected_without_echo(self):
        for name in TOOLS:
            for payload in (b'{"a":"secret-value","a":1}', b'{"a":NaN}', b'\xff', b'[' * 5000,
                            b'{"config":"secret-value"}', b'{}{}', b'[]'):
                with self.subTest(name=name, size=len(payload)):
                    self.invoke(name, payload, invalid=True)
