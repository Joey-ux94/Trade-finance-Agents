"""V4 acceptance tests through Python, pipes and the actual Office archives."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from trade_finance.v4 import assess, demo, export


ROOT = Path(__file__).resolve().parents[1]


def cli(*args, payload=b"", code=0):
    p = subprocess.run([sys.executable, "-m", "trade_finance.v4", *args], input=payload,
                       capture_output=True, timeout=15, cwd=ROOT)
    if p.returncode != code or b"Traceback" in p.stderr:
        raise AssertionError((p.returncode, p.stderr))
    return p


def worksheet(folder):
    with ZipFile(folder / "tresorerie.xlsx") as book:
        xml = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
        return {node.get("r"): node for node in xml.findall(".//{*}c")}


class V4Tests(unittest.TestCase):
    def setUp(self):
        self.data = demo()
        self.record = self.data["review"]["working_capital"][0]
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "new"

    def test_pipe_and_agent_envelope_produce_identical_results(self):
        expected = assess(self.data)
        packet = self.data["review"]
        self.data["review"] = {
            "schema_version": "1.0", "as_of_date": packet["as_of_date"], "source_policy": "free_only_strict",
            "agent_outputs": {
                "01": {"working_capital": [self.record], "source_registry": packet["source_registry"]},
                "02": {"source_registry": []}, "03": {"source_registry": []},
                "04": {"source_registry": [], "compliance_findings": packet["compliance_findings"]},
                "05": {"opportunity_pipeline": packet["opportunity_pipeline"], "memo": "PRIVATE"},
            },
        }
        payload = json.dumps(self.data).encode()
        self.assertEqual(json.loads(cli(payload=payload).stdout), expected)
        html = cli("--output", "html", payload=payload).stdout
        self.assertNotIn(b"PRIVATE", html)
        self.assertIn(b"23,7", html)
        self.assertNotIn(b"Ateliers", html)
        export(self.data, self.output, bundle=True)
        self.assertEqual(html.strip(), (self.output / "cockpit.html").read_bytes().strip())

    def test_no_result_on_malformed_or_ambiguous_request(self):
        for raw in (b'{"review": {"a":"PRIVATE","a":0}}', b"[]", b"NaN", b"\xff", b" " * 2_000_001):
            with self.subTest(payload=raw[:12]):
                p = cli("--directory", self.output, "--output", "bundle", payload=raw, code=2)
                self.assertEqual(p.stdout, b"")
                self.assertNotIn(b"PRIVATE", p.stderr)
                self.assertFalse(self.output.exists())
        cli("--demo", "--output", "office", code=2)
        cli("--demo", "--directory", self.output, code=2)

    def test_unknown_stress_prevents_misleading_ceo_minimum(self):
        self.record["purchases"] = self.record["credit_purchases"] = None
        profile = assess(self.data)["profiles"]
        self.assertEqual(profile["treasurer"]["cash_by_scenario"]["improvement"], "16.000000")
        self.assertEqual(profile["ceo"]["incomplete_scenarios"], 1)
        self.assertIsNone(profile["ceo"]["worst_modelled_cash"])

    def test_peer_date_must_match_a_financial_source(self):
        self.data["peers"]["target"]["publication_date"] = "2026-03-05"  # separate customer disclosure
        with self.assertRaisesRegex(ValueError, "publication date"):
            export(self.data, self.output)
        self.assertFalse(self.output.exists())
        self.record["source_ids"].append("S2")
        self.assertIsNotNone(assess(self.data)["benchmark"])
        self.data["peers"]["target"]["publication_date"] = "2026-02-01"
        with self.assertRaisesRegex(ValueError, "latest dated"):
            assess(self.data)

    def test_single_run_bundle_cross_checks_native_formats(self):
        cli("--demo", "--output", "bundle", "--directory", self.output)
        self.assertEqual({p.name for p in self.output.iterdir()},
                         {"assessment.json", "cockpit.html", "comite.pptx", "tresorerie.xlsx"})
        result = json.loads((self.output / "assessment.json").read_bytes())
        self.assertEqual(result, assess(self.data))
        self.assertFalse(result["external_action_authorized"])
        self.assertEqual(result["decisions"][0]["disposition"], "hold")
        for filename in ("comite.pptx", "tresorerie.xlsx"):
            with ZipFile(self.output / filename) as package:
                self.assertIsNone(package.testzip())
                parts = []
                for name in package.namelist():
                    self.assertFalse(name.endswith(".bin"))
                    if name.endswith((".xml", ".rels")):
                        raw = package.read(name)
                        self.assertNotIn(b'TargetMode="External"', raw)
                        self.assertNotIn(b"{{", raw)
                        parts.extend(ET.fromstring(raw).itertext())
                content = " ".join(parts)
                for text in ("Cas fictif", "1 piste en attente", "S1", "2026-03-31", "Aucune action externe"):
                    self.assertIn(text, content)
                if filename.endswith("pptx"):
                    self.assertEqual(content.count("1 piste en attente"), 6)
                    for text in ("23,70", "16,00", "-15,50", "55,00", "0,30"):
                        self.assertIn(text, content)
        cells = worksheet(self.output)
        for ref, expected in {"C10": 57, "D10": 65, "E10": 8, "C19": 60, "E19": 40,
                              "G19": 16, "G27": 24, "G28": .3, "C29": 23.7}.items():
            self.assertIsNotNone(cells[ref].find("{*}f"))
            self.assertAlmostEqual(float(cells[ref].findtext("{*}v")), expected)

    def test_missing_and_changed_inputs_never_reuse_sample_results(self):
        self.data["peers"] = None
        self.record.update(credit_sales=None, revenue=400, trade_receivables_close=None)
        self.data["scenarios"]["receivables_finance"] = None
        self.data["review"]["source_registry"][0]["title"] = "=INPUT_FROM_REPORT()"
        export(self.data, self.output)
        cells = worksheet(self.output)
        self.assertEqual(cells["G7"].findtext("{*}v"), "400")
        for ref in ("C23", "G23", "D7", "C29", "G19"):
            self.assertIsNone(cells[ref].find("{*}v"))
        self.assertIn("approximation", cells["B11"].findtext("{*}v"))
        self.assertIn("G27-G28", cells["C29"].findtext("{*}f"))
        for name in ("comite.pptx", "tresorerie.xlsx"):
            with ZipFile(self.output / name) as package:
                content = b"".join(package.read(key) for key in package.namelist())
                self.assertNotIn(b"INPUT_FROM_REPORT", content)
                self.assertNotIn(b"23,70", content)
                self.assertNotIn(b"Ateliers", content)

    def test_excel_precision_loss_is_rejected_before_writing(self):
        self.record["inventory_close"] = "123456789012345.000001"
        self.assertIn("123456789012371.000001", json.dumps(assess(self.data)))
        with self.assertRaisesRegex(ValueError, "precision"):
            export(self.data, self.output)
        self.assertFalse(self.output.exists())

    def test_existing_results_cannot_be_overwritten(self):
        self.output.mkdir()
        existing = self.output / "tresorerie.xlsx"
        existing.write_bytes(b"prior")
        result = cli("--output", "office", "--directory", self.output, "--demo", code=2)
        self.assertNotIn(str(self.output).encode(), result.stderr)
        self.assertEqual(existing.read_bytes(), b"prior")
        self.assertEqual(list(self.output.iterdir()), [existing])
