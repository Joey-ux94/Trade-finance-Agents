"""The senior views rank work and price trade-offs. They never promote a file or fill a gap."""

import json
import unittest
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from trade_finance.direction import direction_view
from trade_finance.office import documents
from trade_finance.report import render
from trade_finance.v4 import assess, demo

ROOT = Path(__file__).resolve().parents[1]


def lead(key="O1", product="Receivables Finance", priority="B", disposition="human_review", *owners):
    return {"opportunity_id": key, "product": product, "priority": priority, "disposition": disposition,
            "reservations": [{"owner": owner, "severity": "hold"} for owner in owners]}


class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.data = demo()
        self.record = self.data["review"]["working_capital"][0]
        self.inputs = self.data["decision_inputs"]

    def view(self, *rows, **extra):
        return direction_view(self.record, self.inputs, list(rows), **extra)

    def chief(self, **extra):
        return self.view(**extra)["chief_executive"]

    def test_team_goes_first_to_the_file_that_can_move(self):
        md = self.view(lead("O1", "SCF", "A", "hold", "Legal", "Compliance"), lead("O2", "Inventory Finance", "C", "monitor"),
                       lead("O3", "Guarantees", "B"), lead("O4", "Receivables Finance", "B"))["managing_director"]
        self.assertEqual([r["opportunity_id"] for r in md["rows"]], ["O4", "O3", "O1", "O2"])
        self.assertEqual((md["decision"], md["lead_opportunity_id"]), ("open_internal_review", "O4"))
        self.assertEqual(md["rows"][2]["first_owner"], "Compliance")
        self.assertIsNone(md["rows"][1]["closing_balance"])
        self.assertIsNone(md["rows"][1]["annual_income_per_10bp"])

    def test_no_team_without_a_live_file(self):
        for rows in ([], [lead(priority="C", disposition="monitor")], [lead(priority="Drop", disposition="drop")]):
            md = self.view(*rows)["managing_director"]
            self.assertEqual((md["decision"], md["lead_opportunity_id"]), ("commit_no_team", None))

    def test_a_blocked_file_can_never_look_open(self):
        for disposition in ("human_review", "monitor", "drop"):
            with self.subTest(disposition=disposition), self.assertRaises(ValueError):
                self.view(lead("O1", "SCF", "A", disposition, "Compliance"))
        result = assess(self.data)
        result["direction"]["managing_director"]["rows"][0]["disposition"] = "human_review"
        with self.assertRaises(ValueError):
            render(result)
        for flag in (True, None, 0):
            result = assess(self.data)
            result["direction"]["external_action_authorized"] = flag
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                render(result)

    def test_income_needs_the_bank_s_own_terms(self):
        row = self.view(lead())["managing_director"]["rows"][0]
        self.assertEqual((row["closing_balance"], row["average_balance"], row["annual_income_per_10bp"]),
                         ("52.000000", "50.000000", "0.050000"))
        self.assertIsNone(row["assumed_annual_income"])
        for terms, expected in (({"share_pct": 50, "margin_pct": "0.8"}, "0.200000"),
                                ({"share_pct": None, "margin_pct": 1}, None), ({"share_pct": 0, "margin_pct": 1}, "0.000000")):
            row = self.view(lead(), bank_terms={"O1": terms})["managing_director"]["rows"][0]
            self.assertEqual(row["assumed_annual_income"], expected)

    def test_invalid_terms_and_rows_are_refused(self):
        good = {"share_pct": 50, "margin_pct": 1}
        for terms in ({"O9": good}, {"O1": {"share_pct": 50}}, {"O1": {**good, "share_pct": 101}}, {"O1": {**good, "margin_pct": -1}},
                      {"O1": {**good, "margin_pct": True}}, {"O1": {**good, "x": 1}}, []):
            with self.subTest(terms=terms), self.assertRaises(ValueError):
                self.view(lead(), bank_terms=terms)
        with self.assertRaises(ValueError):
            self.view(lead(product="Guarantees"), bank_terms={"O1": good})
        for change in ({"product": "Loan"}, {"priority": "S"}, {"disposition": "won"}, {"opportunity_id": "a b"}, {"opportunity_id": 1},
                       {"reservations": None}, {"reservations": [{"owner": "Sales", "severity": "hold"}]},
                       {"reservations": [{"owner": "Legal", "severity": "none"}]}, {"extra": 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.view({**lead(), **change})
        with self.assertRaises(ValueError):
            self.view(lead(), lead())
        with self.assertRaises(ValueError):
            self.view(*(lead(f"O{i}") for i in range(101)))

    def test_allocation_adds_up_and_never_fills_a_gap(self):
        split = self.chief()["allocation"]
        self.assertEqual(split, {"free_cash_flow": "18.000000", "shareholder_returns": "9.000000", "missing": [],
                                 "returns_share_of_free_cash_flow_pct": "50.0", "left_after_uses": "-5.000000"})
        for key in ("operating_cash_flow", "capital_expenditure", "acquisitions", "equity_investments", "dividends", "share_buybacks"):
            self.inputs = deepcopy(self.data["decision_inputs"])
            del self.inputs["facts"][key]
            chief = self.chief()
            with self.subTest(key=key):
                self.assertEqual(chief["allocation"]["missing"], [key])
                self.assertIsNone(chief["allocation"]["left_after_uses"])
                self.assertEqual(chief["trade_offs"][0], {"code": "uses_above_cash_flow", "amount": None, "collection_days": None})
        self.inputs = None
        chief = self.chief()
        self.assertEqual(len(chief["allocation"]["missing"]), 6)
        self.assertIsNone(chief["trade_offs"][1]["amount"])

    def test_partial_uses_are_not_shown_as_a_total(self):
        del self.data["decision_inputs"]["facts"]["acquisitions"]
        deck = documents(assess(self.data), self.record)["comite.pptx"]
        with ZipFile(BytesIO(deck)) as package:
            texts = [t.text for t in ET.fromstring(package.read("ppt/slides/slide6.xml")).iter() if t.tag.endswith("}t")]
        self.assertEqual(texts[texts.index("Investir et acquérir") + 1:][:2], ["À obtenir", "Tableau des flux"])
        self.assertIn("Il manque acquisitions.", " ".join(texts))

    def test_no_downside_means_untested_not_safe(self):
        self.data["scenarios"]["scenarios"].pop()
        chief = assess(self.data)["direction"]["chief_executive"]
        self.assertEqual(chief["trade_offs"][2], {"code": "modelled_stress", "amount": None, "collection_days": None})
        self.assertIsNone(chief["cash_after_stress"])

    def test_every_use_of_cash_reaches_the_result(self):
        for key in ("capital_expenditure", "acquisitions", "equity_investments", "dividends", "share_buybacks"):
            self.inputs = deepcopy(self.data["decision_inputs"])
            self.inputs["facts"][key]["value"] = 1000
            with self.subTest(key=key):
                self.assertLess(float(self.chief()["allocation"]["left_after_uses"]), -900)

    def test_payout_share_needs_a_positive_free_cash_flow(self):
        for flow in (12, 3, "-4"):
            self.inputs["facts"]["operating_cash_flow"]["value"] = flow
            self.assertIsNone(self.chief()["allocation"]["returns_share_of_free_cash_flow_pct"])

    def test_uses_of_cash_cannot_be_negative(self):
        for key in ("capital_expenditure", "acquisitions", "equity_investments", "dividends", "share_buybacks"):
            self.inputs = deepcopy(self.data["decision_inputs"])
            self.inputs["facts"][key]["value"] = "-1"
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.chief()

    def test_trade_offs_are_priced_in_exact_collection_days(self):
        chief = self.chief(stress_cash_effect="-15.5", funding_net_proceeds="23.7")
        self.assertEqual({r["code"]: (r["amount"], r["collection_days"]) for r in chief["trade_offs"]}, {
            "uses_above_cash_flow": ("5.000000", "5.0"), "short_debt_above_cash": ("0.000000", "0.0"),
            "modelled_stress": ("15.500000", "15.5"), "hypothetical_draw": ("23.700000", "23.7")})
        self.assertEqual(chief["cash_after_stress"], "6.500000")
        self.assertEqual([r["cash_per_day"] for r in chief["levers"]], ["1.000000", "0.600000", "0.500000"])
        self.record.update(credit_sales="0.000365", revenue=None)
        self.assertEqual(self.chief()["trade_offs"][0]["collection_days"], "5000000.0")

    def test_missing_volumes_and_estimates_stay_visible(self):
        self.record.update(credit_sales=None, credit_purchases=None, purchases=None)
        levers = {r["driver"]: r for r in self.chief()["levers"]}
        self.assertTrue(levers["dso"]["proxy"])
        self.assertEqual((levers["dpo"]["cash_per_day"], levers["dpo"]["basis"], levers["dpo"]["proxy"]), (None, None, False))
        self.record["revenue"] = None
        chief = self.chief()
        self.assertEqual(chief["trade_offs"][0], {"code": "uses_above_cash_flow", "amount": "5.000000", "collection_days": None})
        self.data["controls"], self.data["peers"] = {}, None
        self.data["scenarios"]["scenarios"] = []
        page = render(assess(self.data))
        self.assertIn("Indisponible", page)

    def test_result_never_changes_a_decision(self):
        full = assess(self.data)
        plain = dict(self.data, decision_inputs=None)
        self.assertEqual(full["decisions"], assess(plain)["decisions"])
        self.data["bank_terms"] = {"O1": {"share_pct": 100, "margin_pct": 5}}
        rich = assess(self.data)
        self.assertEqual((rich["decisions"], rich["controls"]), (full["decisions"], full["controls"]))
        self.assertIs(rich["direction"]["external_action_authorized"], False)
        self.assertEqual(rich["direction"]["managing_director"]["decision"], "clear_reservations_first")

    def test_boards_name_the_decision_the_gap_and_the_audience(self):
        page = render(assess(self.data))
        for text in ("Lever d’abord les réserves de O1", "Les emplois dépassent le flux d’exploitation de 5 M€", "à ne jamais remettre au client",
                     "Arrêter si", "[S1, p. 42]", "Rien à décider sur ce point"):
            self.assertIn(text, page)
        self.assertNotIn("Hypothèse de la banque", page)
        self.data["bank_terms"] = {"O1": {"share_pct": 50, "margin_pct": "0.8"}}
        self.assertIn("Hypothèse de la banque", render(assess(self.data)))
        self.data["decision_inputs"] = None
        page = render(assess(self.data))
        self.assertIn("Allocation impossible à juger", page)
        self.assertNotIn("Il reste", page)

    def test_managing_director_never_quotes_a_file_that_is_not_open(self):
        page = render(assess(self.data))
        panel = page.split(">Managing Director</h3>")[1].split("</section>")[0]
        self.assertNotIn("Point à vérifier", panel)
        self.assertIn("Point à vérifier", page)

    def test_deck_adds_two_decision_slides_and_keeps_the_template(self):
        self.data["review"]["opportunity_pipeline"][0]["opportunity_id"] = "O1"
        deck = documents(assess(self.data), self.record, synthetic=True)["comite.pptx"]
        with ZipFile(BytesIO(deck)) as package:
            names = package.namelist()
            self.assertEqual(len(names), len(set(names)))
            slides = sorted(n for n in names if n.startswith("ppt/slides/slide"))
            self.assertEqual(slides, [f"ppt/slides/slide{i}.xml" for i in range(1, 7)])
            links = package.read("ppt/_rels/presentation.xml.rels")
            types = package.read("[Content_Types].xml")
            order = ET.fromstring(package.read("ppt/presentation.xml")).findall(".//{*}sldId")
            self.assertEqual(len({s.get("id") for s in order}), 6)
            for index in range(1, 7):
                ET.fromstring(package.read(f"ppt/slides/slide{index}.xml"))
                self.assertIn(f"slide{index}.xml".encode(), links)
                self.assertIn(f"/ppt/slides/slide{index}.xml".encode(), types)
                self.assertIn(f"0{index} / 06".encode(), package.read(f"ppt/slides/slide{index}.xml"))
            for index in (5, 6):
                relations = package.read(f"ppt/slides/_rels/slide{index}.xml.rels")
                self.assertNotIn(b"notesSlide", relations)
                self.assertIn(b"slideLayout6.xml", relations)
            bank, chief = (package.read(f"ppt/slides/slide{i}.xml").decode() for i in (5, 6))
        self.assertIn("Ne jamais la remettre au client", bank)
        self.assertIn("Aucune action externe autorisée", bank)
        self.assertIn("-5,00", chief)
        self.data["decision_inputs"] = None
        deck = documents(assess(self.data), self.record)["comite.pptx"]
        with ZipFile(BytesIO(deck)) as package:
            chief = package.read("ppt/slides/slide6.xml").decode()
        self.assertIn("Allocation à compléter", chief)
        self.assertNotIn("0,00", chief)

    def test_agents_require_both_views_and_keep_the_first_one_inside_the_bank(self):
        read = lambda name: (ROOT / name).read_text(encoding="utf-8")
        rules = read("prompts/20_EXECUTIVE_EXPORT.md")
        for text in ("mandatory in every cockpit", "Managing Director, bank only", "CEO and General Manager", "Never estimate them",
                     "name it and give no verdict", "Keep the first view out of any file meant for the company", "scripts/direction.py"):
            self.assertIn(text, rules)
        self.assertIn("17. Senior Decisions", read("prompts/06_ARTIFACT_BUILDER_AGENT.md"))
        self.assertIn("Remove the first block from any version meant for the company", read("prompts/06B_EXECUTIVE_BRIEF_AGENT.md"))
        self.assertIn("Always run `direction.py`", read("SKILL.md"))
        self.assertIn("ne jamais la remettre au client".casefold(), (ROOT / "trade_finance/office.py").read_text(encoding="utf-8").casefold())

    def test_labels_stay_inert(self):
        self.data["review"]["opportunity_pipeline"][0]["trade_finance_product"] = "ESG-linked Trade"
        self.data["controls"] = {}
        result = assess(self.data)
        self.assertEqual(result["direction"]["managing_director"]["rows"][0]["flow"], None)
        self.assertIn("Aucun solde publié", render(result))
        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
