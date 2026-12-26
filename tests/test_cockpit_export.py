"""The export contract keeps the hold, refuses unsafe links and hidden characters, and never hides a gap."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas/cockpit-export.schema.json").read_text(encoding="utf-8"))
EXAMPLE = json.loads((ROOT / "examples/cockpit-export.json").read_text(encoding="utf-8"))


class ExportContract(unittest.TestCase):
    def setUp(self):
        self.data = deepcopy(EXAMPLE)
        self.check = Draft202012Validator(SCHEMA)

    def test_schema_and_example_are_valid(self):
        Draft202012Validator.check_schema(SCHEMA)
        self.assertEqual(list(self.check.iter_errors(self.data)), [])

    def test_each_standard_view_can_carry_a_headline(self):
        views = SCHEMA["properties"]["headlines"]["items"]["properties"]["view"]["enum"]
        self.assertIn("direction", views)
        self.assertEqual(views, SCHEMA["properties"]["view_notes"]["items"]["properties"]["view"]["enum"])
        self.data["headlines"] = [{"view": view, "text": "Une phrase"} for view in views]
        self.assertEqual(list(self.check.iter_errors(self.data)), [])
        self.data["headlines"].append({"view": "autre", "text": "Une phrase"})
        self.assertNotEqual(list(self.check.iter_errors(self.data)), [])

    def test_unsafe_changes_are_refused(self):
        changes = {
            "hold sent to a client": lambda d: d["diffusion"].update(client_ready=True),
            "external action": lambda d: d["diffusion"].update(external_action_authorized=True),
            "opportunity marked ready": lambda d: d["opportunities"][0].update(client_ready=True),
            "partner need scored": lambda d: d["partner_needs"][0].update(scored=True),
            "script link": lambda d: d["sources"][0].update(url="javascript:alert(1)"),
            "plain http link": lambda d: d["sources"][0].update(url="http://example.com"),
            "quoted link": lambda d: d["sources"][0].update(url='https://x"onclick=1'),
            "direction mark": lambda d: d["entities"][0].update(name="Nordlys \u202e55"),
            "stake above 100": lambda d: d["entities"][0].update(investor_stake_percent=101),
            "amount as text": lambda d: d["entities"][0].update(maximum_commitment="55"),
            "figure without source": lambda d: d["metrics"][0].update(source_ids=[]),
            "unknown field": lambda d: d.update(password="x"),
            "no hold block": lambda d: d.pop("diffusion"),
            "treasury view dropped": lambda d: d.pop("treasury"),
            "activity view dropped": lambda d: d.pop("activity"),
            "compliance findings dropped": lambda d: d["compliance"].pop("official_findings"),
            "company profiles dropped": lambda d: d.pop("company_profiles"),
            "no company profile": lambda d: d.update(company_profiles=[]),
            "profile link in plain http": lambda d: d["company_profiles"][0].update(website_url="http://a.example/"),
            "profile link with a user": lambda d: d["company_profiles"][0].update(website_url="https://a.example@evil.example/"),
            "profile link with parameters": lambda d: d["company_profiles"][0].update(website_url="https://a.example/?x=1"),
            "profile link with a hidden line": lambda d: d["company_profiles"][0].update(website_url="https://a.example/\n"),
            "official site without address": lambda d: d["company_profiles"][0].update(website_url=None),
            "withheld site with a link": lambda d: d["company_profiles"][0].update(website_status="withheld", website_note="x"),
            "no site and no reason": lambda d: d["company_profiles"][0].update(website_status="none_found", website_url=None),
            "role without source": lambda d: d["company_profiles"][0].update(source_ids=[]),
            "unknown role without question": lambda d: d["company_profiles"][0].update(purpose=None, basis=None),
            "senior views dropped": lambda d: d.pop("leadership"),
            "bank view opened to the client": lambda d: d["leadership"]["managing_director"].update(audience="client"),
            "blocked file shown as open": lambda d: d["leadership"]["managing_director"]["rows"][0].update(stage="open_internal_review"),
            "income without a balance": lambda d: d["leadership"]["managing_director"]["rows"][0].update(balance=None),
            "balance without source": lambda d: d["leadership"]["managing_director"]["rows"][0].update(source_ids=[]),
            "no reason to stop": lambda d: d["leadership"]["managing_director"].update(stop_if=[]),
            "allocation without source": lambda d: d["leadership"]["chief_executive"]["allocation"][0].update(source_ids=[]),
            "one-sided trade-off": lambda d: d["leadership"]["chief_executive"]["trade_offs"][0].pop("other_option"),
            "no trade-off": lambda d: d["leadership"]["chief_executive"].update(trade_offs=[]),
            "notes dropped": lambda d: d.pop("view_notes"),
            "signal without source": lambda d: d.update(public_signals=[{"verified": False, "text": "x", "source_ids": []}]),
        }
        for name, change in changes.items():
            self.setUp()
            change(self.data)
            with self.subTest(name=name):
                self.assertTrue(list(self.check.iter_errors(self.data)))

    def test_every_reference_is_listed(self):
        listed = {row["source_id"] for row in EXAMPLE["sources"]}

        def used(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    yield from item if key == "source_ids" else used(item)
            elif isinstance(value, list):
                for item in value:
                    yield from used(item)
        self.assertEqual(set(used(EXAMPLE)) - listed, set())

    def test_builder_requires_the_four_actions(self):
        text = (ROOT / "prompts/06_ARTIFACT_BUILDER_AGENT.md").read_text(encoding="utf-8")
        for rule in ("### Print and export", "PDF", "JSON", "CSV", "cockpit-export.schema.json", "formula", "hold"):
            self.assertIn(rule, text)


if __name__ == "__main__":
    unittest.main()
