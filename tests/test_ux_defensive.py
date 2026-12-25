"""Usability changes must never relax a control, leak case text or alter a decision."""

import json
import subprocess
import sys
import unittest
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts.build_skill import build
from tests.test_connector import CUTOFF, row, series, synthetic
from trade_finance.connector import from_companyfacts
from trade_finance.office import documents
from trade_finance.review import review
from trade_finance.v4 import _assess, demo

ROOT = Path(__file__).resolve().parents[1]
CANARY = "CONFIDENTIAL-CANARY"


def message(packet):
    try:
        review(packet)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("invalid packet accepted")


class ErrorGuidance(unittest.TestCase):
    def setUp(self):
        self.packet = demo()["review"]

    def test_names_every_missing_contract_field(self):
        del self.packet["opportunity_pipeline"][0]["limitation"]
        del self.packet["source_registry"][1]["origin_id"]
        text = message(self.packet)
        self.assertIn("limitation", text)
        self.assertIn("origin_id", text)

    def test_lists_allowed_values_without_echoing_the_supplied_one(self):
        self.packet["source_registry"][0]["freshness"] = CANARY
        text = message(self.packet)
        self.assertIn("Historical", text)
        self.assertNotIn(CANARY, text)

    def test_never_echoes_unknown_keys_or_free_text(self):
        self.packet["opportunity_pipeline"][0][CANARY] = CANARY
        self.packet["opportunity_pipeline"][0]["score"] = CANARY
        self.assertNotIn(CANARY, message(self.packet))

    def test_message_stays_bounded(self):
        self.packet["source_registry"] = [{} for _ in range(300)]
        self.assertLess(len(message(self.packet)), 2500)


class FreshnessLabel(unittest.TestCase):
    def setUp(self):
        self.packet = demo()["review"]

    def test_old_evidence_cannot_be_labelled_current(self):
        for label in ("Current", "Recent"):
            packet = deepcopy(self.packet)
            packet["source_registry"][1].update(publication_date="2010-01-01", freshness=label)
            with self.subTest(label=label):
                self.assertIn("freshness", message(packet))

    def test_boundary_and_honest_label(self):
        for published, label, valid in (("2024-03-31", "Recent", True), ("2024-03-30", "Recent", False),
                                        ("2010-01-01", "Historical", True)):
            packet = deepcopy(self.packet)
            packet["source_registry"][1].update(publication_date=published, freshness=label)
            with self.subTest(published=published, label=label):
                if valid:
                    review(packet)
                else:
                    message(packet)

    def test_old_regulation_in_force_is_still_usable(self):
        rule = dict(self.packet["source_registry"][0], source_id="R1", origin_id="r1",
                    evidence_role="compliance", source_type="Regulatory", publication_date="2012-01-01")
        self.packet["source_registry"].append(rule)
        review(self.packet)


class ConnectorConfirmation(unittest.TestCase):
    def setUp(self):
        self.document = synthetic()
        self.facts = self.document["facts"]["us-gaap"]
        self.facts["AccountsReceivableNetCurrent"] = series(row(70, "2023-12-31"), row(50))

    def test_preview_is_offered_but_never_applied(self):
        staged = from_companyfacts(self.document, CUTOFF)
        item = next(c for c in staged["confirmations"] if c["field"] == "trade_receivables")
        self.assertEqual(item["indicative_dso_days"], "60.00")
        self.assertIs(item["applied"], False)
        record = staged["working_capital"][0]
        self.assertIsNone(record["trade_receivables_open"])
        self.assertIsNone(record["trade_receivables_close"])
        checked = review({"schema_version": "1.0", "as_of_date": CUTOFF, "source_policy": "free_only_strict",
                          "source_registry": staged["source_registry"], "working_capital": [record],
                          "opportunity_pipeline": [], "compliance_findings": []})
        self.assertIsNone(checked["working_capital"][0]["dso_days"])
        self.assertIsNone(checked["working_capital"][0]["ccc_days"])

    def test_no_preview_from_one_sided_or_conflicting_balances(self):
        for rows in ([row(50)], [row(70, "2023-12-31"), row(50), row(51)]):
            self.facts["AccountsReceivableNetCurrent"] = series(*rows)
            staged = from_companyfacts(self.document, CUTOFF)
            items = [c for c in staged["confirmations"] if c["field"] == "trade_receivables"]
            self.assertTrue(all(c["indicative_dso_days"] is None for c in items))


class PrintLayout(unittest.TestCase):
    def test_fits_one_page_wide_without_touching_values_or_formulas(self):
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        result, record = _assess(demo())
        with ZipFile(BytesIO(documents(result, record, synthetic=True)["tresorerie.xlsx"])) as book:
            new = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
        with ZipFile(ROOT / "templates/treasury.xlsx") as book:
            old = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
        self.assertEqual(new.find(f"{ns}sheetPr/{ns}pageSetUpPr").get("fitToPage"), "1")
        self.assertEqual(new.find(f"{ns}pageSetup").get("fitToWidth"), "1")
        order = [node.tag for node in new]
        self.assertEqual(order.index(f"{ns}pageSetup"), order.index(f"{ns}pageMargins") + 1)
        formulas = lambda tree: [(c.get("r"), c.findtext(f"{ns}f")) for c in tree.iter(f"{ns}c")]
        self.assertEqual(formulas(new), formulas(old))


class FrontDoor(unittest.TestCase):
    """Text regressions only. They do not prove model behaviour."""

    def test_closing_message_is_localised_and_actionable_but_keeps_holds(self):
        text = (ROOT / "prompts/00_USER_ENTRYPOINT.md").read_text(encoding="utf-8")
        self.assertIn("Translate every label", text)
        self.assertIn("To unblock", text)
        self.assertIn("never release a hold", text)


class PortableParity(unittest.TestCase):
    def test_zip_scripts_carry_the_same_behaviour(self):
        document = synthetic()
        packet = demo()["review"]
        del packet["opportunity_pipeline"][0]["limitation"]
        with TemporaryDirectory() as tmp:
            build(Path(tmp) / "skill.zip")
            with ZipFile(Path(tmp) / "skill.zip") as archive:
                archive.extractall(tmp)

            def run(name, payload):
                return subprocess.run([sys.executable, "-I", f"{tmp}/scripts/{name}"], capture_output=True,
                                      input=json.dumps(payload).encode(), check=False)
            staged = run("companyfacts.py", {"companyfacts": document, "as_of_date": CUTOFF})
            self.assertEqual(staged.returncode, 0)
            self.assertIn("confirmations", json.loads(staged.stdout))
            rejected = run("check_cockpit.py", packet)
            self.assertEqual(rejected.returncode, 2)
            self.assertIn("limitation", json.loads(rejected.stdout)["error"])


if __name__ == "__main__":
    unittest.main()
