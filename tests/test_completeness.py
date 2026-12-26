"""An export that drops part of the screen must be reported, and a figure can never be waved through."""

import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.build_skill import build
from trade_finance.completeness import check_exports

ROOT = Path(__file__).resolve().parents[1]
CANARY = "CONFIDENTIAL-CANARY"
SCREEN = ["Délai client publié", "64 jours", "Dette de 32,4 Md$ fin octobre 2025. [S2, Note 9]", "−6,4 pt", "Sirius (≈ 12 %)"]
PDF = "Délai client\npublié 64 jours Dette de 32,4 Md$ fin octobre\n2025. [S2] −6,4 pt Sirius (≈ 12 %)"
JSON = '{"label":"Délai client publié","display":"64 jours","text":"Dette de 32,4 Md$ fin octobre 2025.","change":-6.4,"holder":"Sirius","share":12}'


def missing(screen=SCREEN, labels=(), **exports):
    result = check_exports(list(screen), exports or {"pdf": PDF, "json": JSON}, list(labels))
    return {(row["export"], row["index"]) for row in result["missing"]}


class Completeness(unittest.TestCase):
    def test_same_facts_in_text_or_as_numbers_pass(self):
        result = check_exports(SCREEN, {"pdf": PDF, "json": JSON}, [])
        self.assertEqual((result["complete"], result["missing"]), (True, []))

    def test_a_dropped_fact_is_reported_for_that_file_only(self):
        self.assertEqual(missing(pdf=PDF.replace("32,4 Md$", ""), json=JSON), {("pdf", 2)})

    def test_a_changed_figure_is_reported(self):
        for wrong in ("32,5", "324", "3,24", "32"):
            with self.subTest(wrong=wrong):
                self.assertIn(("pdf", 2), missing(pdf=PDF.replace("32,4", wrong)))

    def test_a_number_alone_does_not_cover_a_sentence(self):
        self.assertIn(("json", 0), missing(screen=["Le stock couvre 64 jours chez un seul fournisseur"], json='{"a":64}'))

    def test_explicit_units_cannot_be_exchanged_in_short_texts(self):
        for before, after in (("5 M€", "5 M$"), ("5 %", "5 jours"), ("5 jours", "5 mois"),
                              ("5,25 Md€", "5.250 M€"), ("5 EUR", "5 USD")):
            with self.subTest(before=before):
                self.assertEqual(missing(screen=[before], pdf=after), {("pdf", 0)})
        self.assertEqual(missing(screen=["5 %"], json='{"share":5}'), set())

    def test_neighbouring_values_do_not_merge(self):
        self.assertEqual(missing(screen=["+310 %"], json="2026-10-25\n310\npercent"), set())
        self.assertEqual(missing(screen=["Données de fin 2023."], pdf="Données de fin 2023. [S1, p. 54] 7,4 %"), set())
        self.assertEqual(missing(screen=["1 200 M€"], pdf="Total 1\u202f200 M€"), set())
        self.assertEqual(missing(screen=["5 %"], pdf="Part de 35 %"), {("pdf", 0)})
        self.assertEqual(missing(screen=["1,3 %"], pdf="Part de 11,35 % et 1,35 %"), {("pdf", 0)})

    def test_near_misses_are_reported(self):
        long = "La société a versé une avance de 1,5 Md$ à une holding avant la fin de l'exercice 2023."
        for screen, export in (("−6,4 pt", '{"change": 6.4}'), ("Hausse de 12", "Hausse de 125"),
                               (long, " ".join(reversed(long.split())))):
            with self.subTest(screen=screen):
                self.assertEqual(missing(screen=[screen], json=export), {("json", 0)})
        self.assertEqual(missing(screen=[long], pdf=long + " [S1, p. 54] 7,4 %"), set())
        self.assertEqual(missing(screen=["Garantie de 10\u200b5 Md$"], pdf="Garantie de 105 Md$"), set())

    def test_source_ids_are_found_inside_references(self):
        self.assertEqual(missing(screen=["S7"], pdf="[S7] Filing"), set())
        self.assertEqual(missing(screen=["S7"], pdf="[S71] Filing"), {("pdf", 0)})

    def test_interface_labels_are_ignored_but_never_a_figure(self):
        self.assertEqual(missing(screen=SCREEN + ["Ajoutez ou retirez une société"],
                                 labels=["Ajoutez ou retirez une société"], pdf=PDF), set())
        for label in ("64 jours", "≈ 12 %", "105 Md$", "EUR 4m"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                check_exports([label], {"pdf": "x"}, [label])

    def test_a_label_absent_from_the_screen_is_refused(self):
        with self.assertRaises(ValueError):
            check_exports(SCREEN, {"pdf": PDF}, ["Autre"])

    def test_hidden_characters_cannot_hide_a_gap(self):
        self.assertIn(("pdf", 0), missing(screen=["Garantie 105\u200b Md$"], pdf="Garantie Md$"))

    def test_report_never_repeats_the_text(self):
        result = check_exports([CANARY], {"pdf": "x"}, [])
        self.assertNotIn(CANARY, json.dumps(result))
        self.assertIn("not", result["notice"])

    def test_malformed_input(self):
        for args in ((None, {}, []), ([], {"pdf": "x"}, []), (["a"], {}, []), (["a"], {"pdf": 3}, []), ([3], {"pdf": "x"}, []),
                     (["a"], {CANARY + " ": "x"}, []), (["a"], {"pdf": "x"}, None), (["a"], {"pdf": " "}, [])):
            with self.subTest(args=args), self.assertRaises(ValueError) as caught:
                check_exports(*args)
            self.assertNotIn(CANARY, str(caught.exception))

    def test_large_input_stays_fast(self):
        start = time.monotonic()
        check_exports([f"Ligne {i} avec 1 {i} et du texte" for i in range(5000)], {"pdf": "1 " * 400_000}, [])
        self.assertLess(time.monotonic() - start, 5)

    def test_zip_script_matches_library(self):
        with TemporaryDirectory() as tmp:
            build(Path(tmp) / "skill.zip")
            with ZipFile(Path(tmp) / "skill.zip") as archive:
                archive.extract("scripts/check_exports.py", tmp)
            script = Path(tmp) / "scripts/check_exports.py"
            self.assertLess(len(script.read_text(encoding="utf-8")), 20_000)
            payload = {"visible_texts": SCREEN, "exports": {"pdf": PDF}, "interface_labels": []}
            run = subprocess.run([sys.executable, "-I", str(script)], input=json.dumps(payload).encode(),
                                 capture_output=True, check=False)
            self.assertEqual(json.loads(run.stdout), check_exports(**payload))

    def test_builder_must_run_it(self):
        text = (ROOT / "prompts/06_ARTIFACT_BUILDER_AGENT.md").read_text(encoding="utf-8")
        for rule in ("scripts/check_exports.py", "every view", "every file"):
            self.assertIn(rule, text)


if __name__ == "__main__":
    unittest.main()
