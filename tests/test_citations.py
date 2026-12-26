"""Every source beyond the supplied report is listed and every figure points to a source."""

import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.build_skill import build

try:
    from trade_finance.citations import check_sources
except ImportError:
    check_sources = None

ROOT = Path(__file__).resolve().parents[1]
CANARY = "CONFIDENTIAL-CANARY"
REGISTRY = [{"source_id": "S1", "title": "Annual report 2025"},
            {"source_id": "S2", "title": "Quarterly filing Q3"}]
LISTING = "\n\n## Sources\n\n**[S1]** Annual report 2025, supplied report\n**[S2]** Quarterly filing Q3, 9 December"


def codes(document, registry=REGISTRY, supplied=("S1",)):
    result = check_sources(document, registry, list(supplied))
    return [(f["code"], f["line"]) for f in result["findings"]]


class Detection(unittest.TestCase):
    def test_complete_document_passes(self):
        result = check_sources("Debt is EUR 40m [S1, p. 12].\nCash is EUR 9m [S2]." + LISTING, REGISTRY, ["S1"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["external_source_ids"], ["S2"])
        self.assertIn("not", result["notice"])

    def test_figure_without_reference(self):
        for figure in ("81,0 Md$", "EUR 40m", "$5", "35 %", "35\u00a0%", "64 jours", "64 days", "1.2 billion",
                       "12 M€", "3 bps", "USD 1,200", "2,5x", "\uff13\uff15%"):
            with self.subTest(figure=figure):
                self.assertIn(("figure_without_source", 1), codes(f"Amount {figure} here\n[S1] [S2]" + LISTING))

    def test_hidden_characters_cannot_hide_a_figure(self):
        for text in ("Sales 5\u200b %", "Sales 5\u00ad %", "Sales \u202e% 5\u202c", "Sales 5\x08 %"):
            with self.subTest(text=ascii(text)):
                found = codes(text + "\nMargin 3 % [S1] [S2]" + LISTING)
                self.assertIn(("hidden_characters", 1), found)
        self.assertIn(("figure_without_source", 1), codes("Sales 5\u200b %\nMargin 3 % [S1] [S2]" + LISTING))

    def test_ordinary_french_spacing_is_not_hidden(self):
        self.assertEqual(codes("Ventes\t1\u202f200\u00a0M€ [S1] [S2]\r" + LISTING), [])

    def test_not_a_measured_figure(self):
        for text in ("Score 4/5, strong", "On 25 December 2026", "FY2027", "Section 7", "Agent 04", "Version 4.0.1"):
            with self.subTest(text=text):
                self.assertEqual(codes(text + "\n[S1] [S2]" + LISTING), [])

    def test_cited_but_unknown(self):
        self.assertIn(("unknown_source", 1), codes("Debt EUR 4m [S9]\n[S1] [S2]" + LISTING))
        self.assertIn(("unknown_source", 1), codes("Debt EUR 4m [S1; S9, p. 2]\n[S2]" + LISTING))

    def test_used_source_missing_from_list(self):
        listing = LISTING.replace("**[S2]** Quarterly filing Q3, 9 December", "")
        self.assertIn(("source_not_listed", None), codes("Cash EUR 9m [S2] [S1]" + listing))

    def test_consulted_but_never_cited(self):
        self.assertIn(("source_never_cited", None), codes("Cash EUR 9m [S1]" + LISTING))

    def test_list_entry_must_carry_the_registered_title(self):
        self.assertIn(("source_not_listed", None),
                      codes("Cash EUR 9m [S2] [S1]" + LISTING.replace("Quarterly filing Q3", "Other")))

    def test_heading_figure_needs_a_source_right_below(self):
        self.assertEqual(codes("## Cash of EUR 9m\n\nPosition at year end [S2] [S1]" + LISTING), [])
        self.assertIn(("figure_without_source", 1), codes("## Cash of EUR 9m\n\nNothing here\n[S2] [S1]" + LISTING))


class Evasion(unittest.TestCase):
    def test_a_reference_elsewhere_does_not_cover_a_bare_figure(self):
        self.assertIn(("figure_without_source", 2), codes("Cash EUR 9m [S1]\nDebt EUR 4m\n[S2]" + LISTING))

    def test_unknown_id_or_plain_brackets_do_not_source_a_figure(self):
        for tag in ("[S9]", "[1]", "[source]", "[ ]", "(S1)", "[S1](https://example.com)"):
            with self.subTest(tag=tag):
                self.assertIn(("figure_without_source", 1), codes(f"Cash EUR 9m {tag}\n[S1] [S2]" + LISTING))

    def test_figures_cannot_hide_in_a_source_entry(self):
        self.assertIn("figure_without_source",
                      [c for c, _ in codes("[S1] [S2]\nS2: cash is EUR 9m" + LISTING)])

    def test_code_fences_and_inference_labels_are_not_exempt(self):
        self.assertIn(("figure_without_source", 2), codes("```\nCash EUR 9m\n```\n[S1] [S2]" + LISTING))
        self.assertIn(("figure_without_source", 1), codes("(inference) Cash EUR 9m\n[S1] [S2]" + LISTING))

    def test_case_and_prefix_do_not_match_another_id(self):
        registry = [*REGISTRY, {"source_id": "S10", "title": "Tenth"}]
        found = codes("Cash EUR 9m [S1] [S2]" + LISTING + "\n**[S10]** Tenth", registry)
        self.assertEqual(found, [("source_never_cited", None)])


class SafeInput(unittest.TestCase):
    def test_output_never_echoes_document_text(self):
        result = check_sources(f"{CANARY} EUR 9m [{CANARY}-1]" + LISTING, REGISTRY, ["S1"])
        self.assertNotIn(CANARY, json.dumps(result))

    def test_invalid_arguments_are_rejected(self):
        twice = [REGISTRY[0], REGISTRY[0]]
        for args in (("", REGISTRY, ["S1"]), (None, REGISTRY, ["S1"]), ("x", [], ["S1"]), ("x", twice, ["S1"]),
                     ("x", REGISTRY, ["S9"]), ("x", REGISTRY, "S1"), ("x", [{"source_id": "S1"}], ["S1"]),
                     ("x", [{"source_id": "a b", "title": "t"}], [])):
            with self.subTest(args=args), self.assertRaises(ValueError):
                check_sources(*args)

    def test_hostile_text_stays_fast_and_bounded(self):
        started = time.monotonic()
        for text in ("[" * 400_000, "9" * 400_000, "[S1," * 100_000, "9 " * 200_000, "EUR 9m\n" * 50_000,
                     "# EUR 9m\n" * 40_000):
            result = check_sources(text, REGISTRY, ["S1"])
            self.assertFalse(result["complete"])
            self.assertLessEqual(len(result["findings"]), 200)
        self.assertLess(time.monotonic() - started, 10)
        self.assertGreater(check_sources("EUR 9m\n" * 500, REGISTRY, ["S1"])["finding_count"], 200)


class Delivery(unittest.TestCase):
    def test_zip_script_runs_alone(self):
        with TemporaryDirectory() as tmp:
            build(Path(tmp) / "skill.zip")
            with ZipFile(Path(tmp) / "skill.zip") as archive:
                archive.extract("scripts/check_sources.py", tmp)
            script = Path(tmp) / "scripts/check_sources.py"
            self.assertLess(len(script.read_text(encoding="utf-8")), 20_000)

            def run(payload):
                return subprocess.run([sys.executable, "-I", str(script)], input=json.dumps(payload).encode(),
                                      capture_output=True, check=False)
            good = run({"document": "Cash EUR 9m", "source_registry": REGISTRY, "supplied_report_ids": ["S1"]})
            self.assertEqual(good.returncode, 0)
            self.assertFalse(json.loads(good.stdout)["complete"])
            self.assertEqual(run({"document": CANARY}).returncode, 2)
            self.assertNotIn(CANARY.encode(), run({"document": CANARY}).stdout)

    def test_published_sample_brief_follows_the_rule(self):
        text = (ROOT / "examples/brief-fr.md").read_text(encoding="utf-8")
        registry = [{"source_id": "S1", "title": "Comptes consolidés fictifs 2025"},
                    {"source_id": "S2", "title": "Publication fictive sur la concentration client"}]
        self.assertEqual(check_sources(text, registry, ["S1"])["findings"], [])

    def test_prompts_state_the_rule(self):
        for name in ("00_USER_ENTRYPOINT", "06_ARTIFACT_BUILDER_AGENT", "06B_EXECUTIVE_BRIEF_AGENT"):
            text = (ROOT / f"prompts/{name}.md").read_text(encoding="utf-8")
            with self.subTest(name=name):
                self.assertTrue("beyond the supplied report" in text)
        for name in ("SKILL.md", "INTEGRATION.md"):
            self.assertTrue("check_sources.py" in (ROOT / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
