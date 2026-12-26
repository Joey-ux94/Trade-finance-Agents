"""The verified template stays editable even when no borrowing or peer data exist."""

import unittest
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from trade_finance.office import documents
from trade_finance.v4 import assess, demo


class DecisionOfficeTests(unittest.TestCase):
    def setUp(self):
        self.data = demo()
        self.record = self.data["review"]["working_capital"][0]

    def facts(self, **values):
        selected = {k: self.record[k] for k in
                    ("entity_id", "scope", "period_start", "period_end", "currency", "unit")}
        selected["facts"] = {k: {"source_id": "S1", "page": i, "value": v}
                             for i, (k, v) in enumerate(values.items(), 10)}
        self.data["decision_inputs"] = selected

    def render(self):
        files = documents(assess(self.data), self.record, synthetic=True)
        slides = []
        with ZipFile(BytesIO(files["comite.pptx"])) as deck:
            for index in (3, 4):
                xml = deck.read(f"ppt/slides/slide{index}.xml")
                self.assertNotIn(b"{{", xml)
                slide = ET.fromstring(xml)
                self.assertEqual(len(slide.findall(".//{*}tr")), 5)
                text = " ".join(t.text or "" for t in slide.findall(".//{*}t"))
                self.assertIn("Aucune action externe autorisée", text)
                self.assertIn("Cas fictif", text)
                self.assertIn("S1", text)
                slides.append(text)
        return slides[0], slides[1], files["tresorerie.xlsx"]

    def test_cash_sign_and_provenance_leave_the_workbook_unchanged(self):
        self.data["peers"] = self.data["scenarios"]["receivables_finance"] = None
        original = self.render()[2]
        self.facts(reported_wc_cash_effect="-12.5", operating_cash_flow=24,
                   cash_equivalents=0, debt_due_one_year=9, committed_undrawn=30)
        cash, checks, book = self.render()
        self.assertEqual(book, original)
        self.assertIn("-8,00", cash)
        self.assertIn("Flux de BFR publié p. 10 -12,50", cash)
        self.assertIn("-4,50", cash)
        self.assertIn("Flux d’exploitation p. 11 24,00", cash)
        self.assertIn("Trésorerie et équivalents 0,00 p. 12", checks)
        self.assertIn("Dette à moins d’un an 9,00 p. 13", checks)
        self.assertIn("Lignes non tirées 30,00 p. 14", checks)
        self.assertIn("-15,50", checks)

    def test_missing_cash_and_incomplete_stress_are_not_zero(self):
        self.data["peers"] = self.data["scenarios"]["receivables_finance"] = None
        self.data["decision_inputs"] = None
        self.record.update(credit_sales=None, trade_payables_open=None, credit_purchases=None, purchases=None)
        cash, checks, _ = self.render()
        self.assertIn("Créances clients", cash)
        self.assertIn("signe inversé n.d.", cash)
        self.assertNotIn("Avance brute", cash)
        self.assertIn("Cycle incomplet, avec approximation", checks)
        self.assertIn("À obtenir", checks)
        self.assertIn("Effet simulé le plus bas n.d.", checks)
        self.assertNotIn("Pairs retenus", checks)

    def test_replacements_are_independent_and_preserve_known_financing(self):
        self.data["peers"]["peers"] = []
        self.data["scenarios"]["scenarios"] = []
        cash, checks, _ = self.render()
        self.assertIn("Produit net théorique", cash)
        self.assertIn("23,70", cash)
        self.assertIn("Contrôles de liquidité", checks)
        self.assertNotIn("Effet simulé", checks)

    def test_usable_peer_panel_and_multiple_sources(self):
        self.data["scenarios"]["receivables_finance"] = None
        self.record["source_ids"].append("S2")
        self.data["peers"]["target"]["publication_date"] = "2026-03-05"
        self.facts(reported_wc_cash_effect=0)
        self.data["decision_inputs"]["facts"]["reported_wc_cash_effect"]["source_id"] = "S2"
        cash, peers, _ = self.render()
        self.assertIn("Flux de BFR publié #2 p. 10 0,00", cash)
        self.assertIn("S1, S2", cash)
        self.assertIn("Comparaison des délais avec les pairs", peers)
