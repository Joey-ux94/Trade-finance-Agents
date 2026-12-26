"""Public contract tests through the same entry points an agent can use."""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from jsonschema import Draft202012Validator

from scripts.build_skill import build
from trade_finance.review import DISCLAIMER, STATUSES, review

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = (ROOT / "examples/review.json").read_bytes()


def invoke(payload, *, cwd=ROOT, script=None, expected=0):
    args = [sys.executable, "-I", script] if script else [sys.executable, "-m", "trade_finance"]
    run = subprocess.run(args, cwd=cwd, input=payload, capture_output=True, timeout=15)
    if run.returncode != expected or run.stderr:
        raise AssertionError((run.returncode, run.stdout, run.stderr))
    return json.loads(run.stdout)


class AgentTests(unittest.TestCase):
    def test_validate_contracts_and_prompt_examples(self):
        for path in (ROOT / "schemas").glob("*.json"):
            Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
        prompts = {}
        for path in (ROOT / "prompts").glob("*.md"):
            content = path.read_text(encoding="utf-8")
            prompts[path.name.split("_")[0]] = content
            for block in re.findall(r"```json\n(.*?)\n```", content, re.S):
                with self.subTest(path=path):
                    json.loads(block)
        schema = json.loads((ROOT / "schemas/review.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(list(STATUSES), schema["$defs"]["finding"]["properties"]["compliance_status"]["enum"])
        for name in ("04", "05", "07", "11"):
            for status in STATUSES:
                self.assertIn(status, prompts[name])
        for name in ("04", "06"):
            self.assertIn(DISCLAIMER, prompts[name])

    def test_synthetic_treasury_and_hold(self):
        result = invoke(EXAMPLE)
        self.assertEqual(result["decisions"][0]["disposition"], "hold")
        self.assertFalse(result["external_action_authorized"])
        numbers = result["working_capital"][0]
        self.assertEqual([numbers[k + "_days"] for k in ("dso", "dio", "dpo", "ccc")],
                         ["50.00", "60.00", "50.00", "60.00"])
        self.assertEqual(numbers["change_trade_working_capital"], "8.000000")
        self.assertNotIn("safest_senior_meeting_wording", json.dumps(result))

    def test_cli_preserves_precision_and_accepts_integral_score(self):
        payload = EXAMPLE.replace(b'"score": 4', b'"score": 4.0')
        payload = payload.replace(b'"inventory_close": 39', b'"inventory_close": 123456789012345.000001')
        result = invoke(payload)
        self.assertEqual(result["working_capital"][0]["closing_trade_working_capital"], "123456789012371.000001")

    def test_hidden_whitespace_never_creates_a_second_origin(self):
        data = json.loads(EXAMPLE)
        data["opportunity_pipeline"][0]["score"] = 5
        for suffix in ("\n", " ", "\r", "\t"):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                data["source_registry"][1]["origin_id"] = "filing-25" + suffix
                review(data)

    def test_no_candidates_or_financial_data(self):
        case = json.loads(EXAMPLE)
        case.update(source_registry=[], opportunity_pipeline=[], working_capital=[])
        result = review(case)
        self.assertEqual(result["decisions"], [])
        self.assertEqual(result["working_capital"], [])
        self.assertFalse(result["external_action_authorized"])

    def test_invalid_inputs_fail_closed_without_echo(self):
        for payload in (b'{"private":"demo-value","private":false}', b'{"a":NaN}',
                        b"\xff", b'{"private":"demo-value"}', b'[' * 5000,
                        b' ' * 2_000_001, EXAMPLE.replace(b'"score": 4', b'"score": 4.2')):
            with self.subTest(size=len(payload)):
                rejected = invoke(payload, expected=2)
                self.assertEqual(set(rejected), {"valid", "error"})
                self.assertFalse(rejected["valid"])
                self.assertNotIn("demo-value", rejected["error"])

    def test_portable_package_parity(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            archive = folder / "test.zip"
            build(archive)
            first = archive.read_bytes()
            build(archive)
            self.assertEqual(first, archive.read_bytes())
            with ZipFile(archive) as package:
                files = package.namelist()
                self.assertEqual([f for f in files if f.endswith("SKILL.md")], ["SKILL.md"])
                self.assertTrue(package.read("SKILL.md").startswith(b"---\nname: trade-finance-cockpit\n"))
                self.assertIn(b"Required Notice:", package.read("NOTICE.md"))
                self.assertEqual(package.read("examples/review.json"), EXAMPLE)
                for fixture in ("scenarios", "peers", "controls", "exposure", "exposure-impact", "exposure-profiles",
                                "decision-inputs", "plan-md", "plan-ceo"):
                    path = f"examples/{fixture}.json"
                    self.assertEqual(package.read(path), (ROOT / path).read_bytes())
                self.assertEqual(set(f for f in files if f.startswith("prompts/")),
                                 {f"prompts/{p.name}" for p in (ROOT / "prompts").glob("*.md")})
                for name in files:
                    self.assertRegex(name, r"^(?:SKILL\.md|INTEGRATION\.md|NOTICE\.md|requirements\.txt|"
                                           r"examples/(?:review|scenarios|peers|controls|exposure|exposure-impact|exposure-profiles|decision-inputs|plan-ceo|plan-md)\.json|"
                                           r"prompts/\w+\.md|schemas/[\w.-]+\.json|"
                                           r"scripts/(?:check_cockpit|benchmark|challenge|check_sources|check_exports|companyfacts|decision_bridge|direction|steering|exposure|exposure_impact|exposure_profiles|simulate)\.py)$")
                    package.read(name).decode("utf-8")
                script = folder / "standalone.py"
                script.write_bytes(package.read("scripts/check_cockpit.py"))
            self.assertEqual(invoke(EXAMPLE, cwd=folder, script=script), invoke(EXAMPLE))
            invalid = EXAMPLE.replace(b'"origin_id": "customer-review"', b'"origin_id": "filing-25"')
            invalid = invalid.replace(b'"score": 4', b'"score": 5')
            rejection = invoke(invalid, cwd=folder, script=script, expected=2)
            self.assertEqual(rejection, invoke(invalid, expected=2))


def envelope():
    case = json.loads(EXAMPLE)
    sources = case.pop("source_registry")
    items = case.pop("opportunity_pipeline")
    items[0].update(rank=1, plain_language_summary="Internal review pending.",
                    compliance_status="not_performed_source_or_tool_unavailable")
    case["agent_outputs"] = {
        "01": {"source_registry": sources, "working_capital": case.pop("working_capital")},
        "02": {"source_registry": [sources[0].copy()], "peer_comps": []},
        "03": {"source_registry": [], "osint_items": []},
        "04": {"source_registry": [], "compliance_findings": case.pop("compliance_findings")},
        "05": {"opportunity_pipeline": items, "trade_finance_heatmap": []},
    }
    return case


class PipelineTests(unittest.TestCase):
    def test_agent_outputs_and_projection_agree(self):
        actual = invoke(json.dumps(envelope()).encode())
        self.assertEqual(actual, review(json.loads(EXAMPLE)))

    def test_global_escalation_is_not_lost(self):
        packet = envelope()
        packet["agent_outputs"]["04"]["compliance_findings"].append({
            "finding_id": "F1", "opportunity_id": None, "scope": "Product",
            "checked_on": packet["as_of_date"], "source_refs": ["S1"],
            "compliance_status": "requires_compliance_escalation_before_discussion",
            "evidence_basis": "Synthetic review issue", "limitation": "End use unknown",
            "recommended_action": "Escalate before discussion",
        })
        result = review(packet)["decisions"][0]
        self.assertEqual(result["priority"], "B")
        self.assertEqual(result["disposition"], "hold")
        self.assertTrue(result["missing_check"])

    def test_summary_cannot_mask_missing_coverage(self):
        packet = envelope()
        metadata = {"compliance_screening_status": "not_performed_source_or_tool_unavailable"}
        packet["agent_outputs"]["04"]["pipeline_metadata"] = metadata
        self.assertTrue(review(packet)["decisions"][0]["missing_check"])
        metadata["compliance_screening_status"] = "conditional_routine"
        with self.assertRaises(ValueError):
            review(packet)

    def test_conflict_requires_reconciliation(self):
        packet = envelope()
        packet["agent_outputs"]["02"]["source_registry"][0]["origin_id"] = "new-origin"
        with self.assertRaises(ValueError):
            review(packet)

    def test_missing_arrays_are_not_silently_discarded(self):
        for key in ("01", "02", "03", "04", "05"):
            packet = envelope()
            packet["agent_outputs"][key] = {}
            with self.subTest(key=key), self.assertRaises(ValueError):
                review(packet)

    def test_unreconciled_compliance_blocks_processing(self):
        for status in ("publicly_blocking_or_prohibited_indicator_identified", "manual_review_required"):
            packet = envelope()
            packet["agent_outputs"]["04"]["pipeline_metadata"] = {"compliance_screening_status": status}
            with self.subTest(status=status), self.assertRaises(ValueError):
                review(packet)
