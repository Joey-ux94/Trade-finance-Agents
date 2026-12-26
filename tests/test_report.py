import unittest
from html.parser import HTMLParser

from trade_finance.report import render
from trade_finance.v4 import assess, demo


class ReportTags(HTMLParser):
    """Inspect native controls and links without executing the inline script."""

    def __init__(self, source):
        super().__init__()
        self.tags = []
        self.links = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.links.extend(value for key, value in attrs if key in ("src", "href", "action"))


class ReportTests(unittest.TestCase):
    def test_baseline_and_scenarios_reference_the_registered_source(self):
        result = assess(demo())
        key = result["analysis"]["baseline"]["source_ids"][0]
        self.assertGreaterEqual(render(result).count(f"[{key}]"), 6)
        result["sources"] = []
        with self.assertRaisesRegex(ValueError, "unlisted"):
            render(result)

    def test_missing_purchases_never_appear_as_an_estimated_input(self):
        from trade_finance.office import _labels
        data = demo()
        data["peers"] = None
        record = data["review"]["working_capital"][0]
        record.update(purchases=None, credit_purchases=None)
        self.assertIn("achats indisponibles", _labels(assess(data), record, False)["flows"])

    def test_internal_dashboard_has_role_and_scenario_controls(self):
        page = render(assess(demo()), synthetic=True)
        tags = ReportTags(page)
        self.assertEqual(tags.tags.count("select"), 2)
        self.assertEqual(tags.tags.count("option"), 16)
        self.assertTrue(all(target.startswith("#") for target in tags.links))
        for fragment in (
            "Démonstration · Données fictives", "Ateliers Boréal", "1 piste suspendue", "Pré-contrôle non réalisé",
            "Aucune action externe autorisée", "Montant purement théorique", "Responsable export",
            "+16 M€", "−15,5 M€", "23,7 M€", "0,25 %", "62,5 j", "peer-4", "01/02/2026",
        ):
            self.assertIn(fragment, page)
        self.assertNotIn("question_to_validate", page)

    def test_escapes_source_titles_and_identifiers_and_excludes_scripts(self):
        result = assess(demo())
        marker = '</title><img src="https://example.invalid/"><script>bad()</script>'
        result["sources"][0]["title"] = marker
        result["analysis"]["baseline"]["entity_id"] = marker
        result["analysis"]["scenarios"][0]["scenario_id"] = marker
        result["analysis"]["scenarios"][0]["warnings"] = [marker]
        result["decisions"][0]["safest_senior_meeting_wording"] = "PRIVATE SCRIPT"
        page = render(result)
        tags = ReportTags(page)
        self.assertNotIn(marker, page)
        self.assertNotIn("PRIVATE SCRIPT", page)
        self.assertNotIn("img", tags.tags)
        self.assertEqual(tags.tags.count("script"), 1)
        self.assertIn("&lt;/title&gt;", page)
        self.assertNotIn("Ateliers Boréal", page)

    def test_missing_peer_group_and_financing_are_visible(self):
        data = demo()
        data["peers"] = None
        data["scenarios"]["receivables_finance"] = None
        data["review"]["working_capital"][0]["inventory_close"] = None
        page = render(assess(data))
        self.assertIn("Aucun échantillon fourni", page)
        self.assertIn("Aucune avance simulée", page)
        self.assertIn("Indisponible", page)
        self.assertNotIn("None", page)

    def test_financing_only_and_missing_fee(self):
        data = demo()
        data["scenarios"]["scenarios"] = []
        data["scenarios"]["receivables_finance"]["fee_pct"] = None
        page = render(assess(data))
        self.assertIn("Aucun scénario d’exploitation fourni", page)
        self.assertEqual(ReportTags(page).tags.count("option"), 14)
        self.assertIn("Indisponible", page)
        self.assertNotIn("23,7 M€", page)

    def test_inconsistent_holds_cannot_be_rendered(self):
        result = assess(demo())
        with self.assertRaises(ValueError):
            render({**result, "external_action_authorized": True})
        result["decisions"][0]["disposition"] = "human_review"
        with self.assertRaises(ValueError):
            render(result)
