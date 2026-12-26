"""Stakes, commitments and gaps. A missing fact must stay visible and must never become a zero."""

import json
import re
import subprocess
import sys
import unittest
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.build_skill import build
from trade_finance.exposure import map_exposures
from trade_finance.exposure_impact import review_impacts
from trade_finance.exposure_profiles import review_profiles
from trade_finance.exposure_view import render

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = json.loads((ROOT / "examples/exposure.json").read_text(encoding="utf-8"))
IMPACT = json.loads((ROOT / "examples/exposure-impact.json").read_text(encoding="utf-8"))
PROFILES = json.loads((ROOT / "examples/exposure-profiles.json").read_text(encoding="utf-8"))
CANARY = "CONFIDENTIAL-CANARY"
# The tool and the export contract must give the same verdict on each address.
BAD_URLS = (
    "http://polaris.example/", "javascript:alert(1)", "//polaris.example", "https://", "https://polaris",
    "https://user@polaris.example/", "https://polaris.example:8443/", "https://polaris.example/?id=" + CANARY,
    "https://polaris.example/#x", "https://polaris.example/%2e%2e", "https://polaris.example/a/../b",
    "https://polaris.example/a//b", "https://xn--polris-cua.example/", "https://p\u043elaris.example/",
    "https://polaris.example/\u202egpj", "https://polaris.example/ ", "https://polaris.example/\n",
    "https://127.0.0.1/", "https://[::1]/", "https://2130706433/", "https://localhost/", "https://intranet.local/",
    "https://polaris.example\\@evil.example/", "https://polaris.example/\"onclick=x", "https://-a.example/",
    "https://bit.ly/abc", "https://www.t.co/abc", "HTTPS://polaris.example/", "https://polaris.example/" + "a" * 300,
    "https://polaris..example/", None, 3, ["https://polaris.example/"],
    "https://sub.localhost/", "https://bit.ly", "https://www.bit.ly/x", "https://polaris.example/..", "https://polaris.example/./a",
    "https://a.b", "https://polaris-.example/", "https://a.xn--p1ai/",
    "https://" + "a." * 124 + "groups/")
GOOD_URLS = ("https://polaris.example", "https://www.polaris.example/fr/index.html", "https://a-b.com.cn/x_y/",
             "https://group.brand/en", "https://bit.ly.example/", "https://local.example/", "https://polaris.example/a..b/.well-known",
             "https://" + "a." * 123 + "example/")


class Case(unittest.TestCase):
    def setUp(self):
        self.data = deepcopy(EXAMPLE)
        self.impact = deepcopy(IMPACT)
        self.profiles = deepcopy(PROFILES)
        self.row = {e["entity_id"]: e for e in self.data["entities"]}

    def run_map(self):
        result = map_exposures(self.data)
        return result, {e["entity_id"]: e for e in result["entities"]}

    def page(self):
        return render(map_exposures(self.data), review_impacts(self.impact), review_profiles(self.profiles))

    def refuse(self, text=""):
        with self.assertRaises(ValueError) as caught:
            map_exposures(self.data)
        self.assertIn(text, str(caught.exception))
        self.assertNotIn(CANARY, str(caught.exception))


class DocumentReview(Case):
    def setUp(self):
        super().setUp()
        self.gaps = [gap for row in self.data["entities"] for gap in row["gaps"]]
        for gap in self.gaps:
            gap.update(searched=["investor_filing"], next_step="public_register")

    def test_one_filing_requires_explicit_mode_and_preserves_every_gap(self):
        self.refuse("two different")
        self.data["document_only"] = False
        self.refuse("two different")
        self.data["document_only"] = True
        result, _ = self.run_map()
        self.assertTrue(result["requires_review"])
        self.assertIs(result["external_action_authorized"], False)
        self.assertEqual(result["gap_count"], len(self.gaps))
        page = self.page()
        self.assertIn("Carte provisoire", page)
        self.assertNotIn('href="https:', page)
        self.assertNotIn("unsafe-inline", page)
        self.assertNotIn(" style=", page)
        self.assertIn('content="no-referrer"', page)

    def test_gap_cannot_reuse_filing_or_claim_other_searches(self):
        self.data["document_only"] = True
        self.gaps[0]["next_step"] = "investor_filing"
        self.refuse("document-only")
        self.gaps[0].update(next_step="public_register", searched=["investor_filing", "press"])
        self.refuse("document-only")

    def test_flag_is_strictly_boolean(self):
        for flag in (1, 0, "yes", None, {}, []):
            self.data["document_only"] = flag
            self.refuse("document_only")

    def test_duplicate_scenario_is_ambiguous(self):
        self.data["document_only"] = True
        self.data["scenarios"].append(deepcopy(self.data["scenarios"][0]))
        self.refuse("duplicate scenario")

    def test_review_from_another_map_is_refused(self):
        self.data["document_only"] = True
        for key in ("entity_ids", "source_ids"):
            self.impact = deepcopy(IMPACT)
            self.impact[key].append("other")
            self.impact["impacts"][0][key].append("other")
            with self.assertRaisesRegex(ValueError, "different exposure"):
                self.page()

    def test_cli_rejects_missing_linked_and_invalid_inputs_privately(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "link").symlink_to(ROOT / "examples/exposure.json")
            (folder / "bad").write_text(CANARY)
            for path in (folder / "link", folder / CANARY, folder / "bad", folder):
                result = subprocess.run([sys.executable, "-m", "trade_finance.exposure_view", path,
                                         "examples/exposure-impact.json", "examples/exposure-profiles.json"],
                                        cwd=ROOT, capture_output=True)
                self.assertEqual((result.returncode, result.stdout), (2, b""))
                for word in (CANARY, tmp, "Traceback"):
                    self.assertNotIn(word.encode(), result.stderr)


class Evidence(Case):
    def test_each_status_has_its_own_label_and_line(self):
        _, rows = self.run_map()
        self.assertEqual({k: (v["stake"]["label"], v["stake"]["line"]) for k, v in rows.items()}, {
            "polaris": ("24.50%", "solid"), "fjord": ("7.50%", "solid"), "aurore": ("3.00-5.00%", "dashed"),
            "nordlys": ("not held yet", "dotted"), "brume": ("not published", "dotted"),
            "tiers": ("not published", "dotted"), "sirius": ("no stake held", "dotted"),
            "famille": ("no stake held", "dotted")})

    def test_minimum_is_never_shown_as_exact(self):
        self.row["fjord"]["stake"]["status"] = "minimum"
        self.assertEqual(self.run_map()[1]["fjord"]["stake"]["label"], ">=7.50%")

    def test_calculated_percent_cannot_be_supplied(self):
        self.row["fjord"]["stake"]["percent"] = "50"
        self.refuse("stake")

    def test_impossible_share_counts_and_ranges(self):
        for key, value in (("shares_held", "20000001"), ("shares_outstanding", "0"), ("held_on", "2026-04-01")):
            data = deepcopy(self.data)
            next(e for e in data["entities"] if e["entity_id"] == "fjord")["stake"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                map_exposures(data)
        self.row["aurore"]["stake"].update(low="6", high="5")
        self.refuse("range")

    def test_distant_share_dates_are_flagged(self):
        self.row["fjord"]["stake"]["outstanding_on"] = "2025-03-31"
        self.assertIn("share_dates_apart", self.run_map()[1]["fjord"]["warnings"])

    def test_estimate_needs_its_assumption_and_every_fact_a_registered_source(self):
        self.row["aurore"]["stake"]["assumption"] = " "
        self.refuse("assumption")
        self.setUp()
        self.row["polaris"]["stake"]["source_ids"] = []
        self.refuse("source")
        self.setUp()
        self.row["polaris"]["commitments"][0]["source_ids"] = ["S9"]
        self.refuse("source")


class Missing(Case):
    def test_every_unknown_requires_a_documented_search(self):
        for entity, field in (("brume", "stake"), ("nordlys", "stake_value"), ("tiers", "identity"),
                              ("tiers", "commitment:c1")):
            self.setUp()
            row = self.row[entity]
            row["gaps"] = [g for g in row["gaps"] if g["field"] != field]
            with self.subTest(entity=entity, field=field):
                self.refuse("gap")

    def test_one_place_searched_is_not_enough(self):
        self.row["brume"]["gaps"][0]["searched"] = ["press", "press"]
        self.refuse("two")

    def test_gap_on_a_known_field_is_refused(self):
        self.row["fjord"]["gaps"] = [dict(self.row["brume"]["gaps"][0])]
        self.refuse("gap")

    def test_unknown_amounts_are_listed_not_counted_as_zero(self):
        result, _ = self.run_map()
        case = result["scenarios"][1]
        self.assertEqual(case["unquantified"], ["nordlys:stake_value", "tiers:commitment:c1", "tiers:stake_value"])
        self.assertIs(case["complete"], False)

    def test_unnamed_group_cannot_receive_a_stake_or_a_link(self):
        self.row["tiers"]["stake"] = {"status": "declared", "percent": "5", "source_ids": ["S1"]}
        self.refuse("unnamed")
        self.setUp()
        self.data["links"][0]["to_id"] = "tiers"
        self.refuse("unnamed")

    def test_conditional_right_is_not_a_holding(self):
        self.row["nordlys"]["stake_value"] = "4"
        self.row["nordlys"]["value_source_ids"] = ["T2"]
        self.row["nordlys"]["gaps"] = []
        self.refuse("conditional")


class Totals(Case):
    def test_cash_and_stake_losses_stay_separate(self):
        case = self.run_map()[0]["scenarios"][0]
        self.assertEqual((case["cash_effective"], case["cash_conditional"], case["stake_loss"]),
                         ("0.000000", "55.000000", "9.000000"))
        self.assertEqual(case["cash_to_liquidity"], "1.38")

    def test_prepayment_is_a_loss_of_value_and_not_a_new_cash_call(self):
        self.data["scenarios"] = [{"scenario_id": "x", "entity_ids": ["nordlys"]}]
        case = self.run_map()[0]["scenarios"][0]
        self.assertEqual((case["cash_conditional"], case["stake_loss"]), ("55.000000", "4.000000"))

    def test_possible_double_count_is_excluded_and_disclosed(self):
        extra = dict(self.row["polaris"]["commitments"][0], commitment_id="g9", amount="7", may_overlap_with="g1")
        self.row["polaris"]["commitments"].append(extra)
        result, _ = self.run_map()
        self.assertEqual(result["scenarios"][1]["cash_effective"], "12.000000")
        self.assertEqual(result["scenarios"][1]["excluded_overlaps"], ["g9"])
        extra["may_overlap_with"] = "zz"
        self.refuse("overlap")

    def test_overlap_cycle_cannot_hide_both_amounts(self):
        self.row["polaris"]["commitments"][0]["may_overlap_with"] = "g2"
        self.row["nordlys"]["commitments"][0]["may_overlap_with"] = "g1"
        self.refuse("overlap")

    def test_overlap_counts_when_its_counterpart_is_outside_the_scenario(self):
        self.row["polaris"]["commitments"][0]["may_overlap_with"] = "g2"
        self.data["scenarios"] = [{"scenario_id": "x", "entity_ids": ["polaris"]}]
        self.assertEqual(self.run_map()[0]["scenarios"][0]["cash_effective"], "12.000000")

    def test_coverage_shows_what_the_map_leaves_out(self):
        self.assertEqual(self.run_map()[0]["coverage"]["percent"], "58.33")
        self.data["investor"]["declared_equity_total"] = "20"
        coverage = self.run_map()[0]["coverage"]
        self.assertIsNone(coverage["percent"])
        self.assertEqual(coverage["reason"], "mapped_exceeds_declared")

    def test_linked_partner_outside_a_scenario_is_flagged(self):
        self.data["scenarios"] = [{"scenario_id": "x", "entity_ids": ["aurore"]}]
        self.assertEqual(self.run_map()[0]["scenarios"][0]["linked_outside"], ["nordlys", "sirius"])

    def test_unknown_liquidity_gives_no_ratio(self):
        self.data["investor"]["liquidity"] = None
        self.assertIsNone(self.run_map()[0]["scenarios"][0]["cash_to_liquidity"])

    def test_result_never_grants_a_decision(self):
        result, _ = self.run_map()
        self.assertIs(result["requires_review"], True)
        self.assertFalse({"score", "priority", "disposition"} & set(re.findall(r'"(\w+)":', json.dumps(result))))


class Holdings(Case):
    def test_companies_under_one_controller_are_added_up(self):
        group = self.run_map()[0]["groups"]
        self.assertEqual(len(group), 1)
        self.assertEqual((group[0]["scenario_id"], set(group[0]["entity_ids"])), ("sirius", {"sirius", "nordlys", "brume"}))
        self.assertEqual((group[0]["cash_conditional"], group[0]["stake_loss"]), ("55.000000", "7.000000"))
        self.assertEqual(group[0]["linked_outside"], ["aurore"])

    def test_minority_holder_does_not_create_a_group(self):
        for link in self.data["links"]:
            link["control"] = False
        self.assertEqual(self.run_map()[0]["groups"], [])

    def test_control_cannot_loop_or_be_shared(self):
        link = {"from_id": "nordlys", "to_id": "sirius", "kind": "ownership", "amount": None, "percent": None,
                "control": True, "source_ids": ["T2"]}
        self.data["links"].append(link)
        self.refuse("loop")
        link.update(from_id="fjord", to_id="brume")
        self.refuse("two controlling")

    def test_control_needs_an_ownership_link(self):
        self.data["links"][0]["control"] = True
        self.refuse("ownership")

    def test_investor_can_only_be_owned(self):
        self.data["links"][-1].update(from_id="investor", to_id="famille")
        self.refuse("link")
        self.setUp()
        self.data["links"][-1].update(kind="supply", percent=None)
        self.refuse("link")
        self.setUp()
        self.data["entities"][0]["entity_id"] = "investor"
        self.refuse("entity")

    def test_company_not_held_cannot_carry_a_stake_value(self):
        self.row["sirius"].update(stake_value="5", value_source_ids=["T2"])
        self.refuse("unheld")

    def test_unnamed_group_cannot_be_called_a_holding(self):
        self.row["tiers"]["role"] = "holding"
        self.refuse("role")


class Impact(Case):
    def bad(self, text):
        with self.assertRaises(ValueError) as caught:
            review_impacts(self.impact)
        self.assertIn(text, str(caught.exception))
        self.assertNotIn(CANARY, str(caught.exception))

    def test_every_area_needs_an_answer(self):
        self.impact["impacts"].pop()
        self.bad("every trade finance area")

    def test_partner_need_is_sent_to_a_separate_review(self):
        rows = {r["area"]: r for r in review_impacts(self.impact)["impacts"]}
        self.assertEqual([k for k, r in rows.items() if r["separate_review"]], ["documentary_credit"])

    def test_effect_needs_sources_companies_and_a_question(self):
        for key, value, text in (("source_ids", [], "source"), ("entity_ids", [], "companies"), ("question", " ", "question"),
                                 ("entity_ids", [CANARY], "unknown entity"), ("effect", CANARY, "effect"), ("basis", None, "basis")):
            self.setUp()
            self.impact["impacts"][0][key] = value
            with self.subTest(key=key):
                self.bad(text)

    def test_never_changes_a_score(self):
        self.assertIsNone(review_impacts(self.impact)["score_change"])
        self.impact["impacts"][0]["score"] = 5
        self.bad("fields")

    def test_hidden_characters_are_refused(self):
        self.impact["impacts"][0]["reason"] = "Sans \u202eeffet"
        self.bad("hidden")

    def test_malformed_input(self):
        for bad in (None, [], {}, {"entity_ids": 1, "source_ids": [], "impacts": []},
                    dict(IMPACT, impacts=[None]), dict(IMPACT, entity_ids=[[]])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                review_impacts(bad)


class Input(Case):
    def test_unknown_fields_duplicates_and_future_dates(self):
        for change in (lambda d: d.update({CANARY: 1}), lambda d: d["entities"].append(d["entities"][0]),
                       lambda d: d.update(as_of_date="2999-01-01"), lambda d: d.update(entities=[]),
                       lambda d: d["scenarios"][0].update(entity_ids=["zz"]),
                       lambda d: d["scenarios"][0].update(entity_ids=["aurore", "aurore"]),
                       lambda d: d["entities"][0].update(stake_value="-1"),
                       lambda d: d["entities"][0]["stake"].update(percent="100.01"),
                       lambda d: d["entities"][0]["commitments"][0].update(kind=CANARY),
                       lambda d: d["links"][0].update(to_id="aurore")):
            self.setUp()
            change(self.data)
            with self.subTest(change=change):
                self.refuse()

    def test_hidden_characters_cannot_disguise_a_name_or_an_amount(self):
        for mark in ("\u202e", "\u200b", "\x1b", "\n", "\u2066"):
            for change in (lambda d, t: d["entities"][0].update(name=t), lambda d, t: d["investor"].update(name=t),
                           lambda d, t: d["source_registry"][0].update(title=t),
                           lambda d, t: d["entities"][4]["gaps"][0].update(question=t)):
                self.setUp()
                change(self.data, f"Polaris {mark}5 M")
                with self.subTest(mark=ascii(mark)):
                    self.refuse("hidden")
        self.setUp()
        self.data["entities"][0]["name"] = "Société à 5\u00a0% et 1\u202f000"
        map_exposures(self.data)

    def test_malformed_types_raise_value_error_only(self):
        for bad in (None, [], "x", {}, {"entities": 3}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                map_exposures(bad)
        for path in ("entities", "links", "scenarios", "investor", "source_registry"):
            for bad in (None, 3, "x", [None], [[]], [3]):
                data = deepcopy(EXAMPLE)
                data[path] = bad
                with self.subTest(path=path, bad=bad), self.assertRaises(ValueError):
                    map_exposures(data)


class Profiles(Case):
    """A reader who clicks a name must learn what the company is for, and never land on a disguised address."""

    def one(self, name):
        return next(p for p in self.profiles["profiles"] if p["name"] == name)

    def bad(self, text=""):
        with self.assertRaises(ValueError) as caught:
            review_profiles(self.profiles)
        self.assertIn(text, str(caught.exception))
        self.assertNotIn(CANARY, str(caught.exception))

    def test_example_covers_every_company_and_the_investor(self):
        result = review_profiles(self.profiles)
        self.assertEqual({p["name"] for p in result["profiles"]},
                         {self.data["investor"]["name"], *(e["name"] for e in self.data["entities"])})
        self.assertIs(result["complete"], True)
        self.assertEqual(result["not_opened"], ["Aurore Données"])

    def test_a_forgotten_company_is_named_and_blocks_the_page(self):
        self.profiles["profiles"] = [p for p in self.profiles["profiles"] if p["name"] != "Sirius Holding"]
        result = review_profiles(self.profiles)
        self.assertEqual((result["complete"], result["missing"]), (False, ["Sirius Holding"]))
        with self.assertRaises(ValueError):
            self.page()
        self.profiles["companies"].remove("Sirius Holding")
        self.assertIs(review_profiles(self.profiles)["complete"], True)
        with self.assertRaises(ValueError):
            self.page()

    def test_unsafe_addresses_are_refused(self):
        original = deepcopy(self.profiles)
        row = next(p for p in self.profiles["profiles"] if p["website"].get("url"))
        row["website"]["url"] = "https://sub.bit.ly/example"
        with self.assertRaises(ValueError):
            review_profiles(self.profiles)
        self.profiles = original
        site = self.one("Polaris Outillage")["website"]
        for url in BAD_URLS:
            site["url"] = url
            with self.subTest(url=ascii(url)):
                self.bad()
        for url in GOOD_URLS:
            site["url"] = url
            with self.subTest(url=url):
                review_profiles(self.profiles)

    def test_export_contract_gives_the_same_verdict_as_the_tool(self):
        schema = json.loads((ROOT / "schemas/cockpit-export.schema.json").read_text(encoding="utf-8"))
        rule = schema["properties"]["company_profiles"]["items"]["properties"]["website_url"]["anyOf"][0]
        for url in BAD_URLS:
            with self.subTest(url=ascii(url)):
                self.assertFalse(isinstance(url, str) and len(url) <= rule["maxLength"] and re.search(rule["pattern"], url))
        for url in GOOD_URLS:
            with self.subTest(url=url):
                self.assertRegex(url, rule["pattern"])

    def test_profiles_are_checked_again_after_the_compliance_screening(self):
        order = (ROOT / "prompts/00_MASTER_ORCHESTRATOR.md").read_text(encoding="utf-8")
        screen = order.index("9. `04_COMPLIANCE_PRE_SCREENING_AGENT.md`")
        self.assertIn("repeat the company profile check of 22", order[screen:order.index("\n", screen)])
        self.assertIn("run the check twice", (ROOT / "prompts/22_EXPOSURE_NETWORK_AGENT.md").read_text(encoding="utf-8"))
        # An update can bring a new alert without running agent 22 again.
        for name in ("10_UPDATE_ON_DEMAND_AGENT", "11_UPDATE_QUARTERLY_AGENT", "00_USER_ENTRYPOINT"):
            with self.subTest(prompt=name):
                self.assertIn("repeat the company profile check of 22 after 04", (ROOT / f"prompts/{name}.md").read_text(encoding="utf-8"))
        self.assertIn("again after 04", (ROOT / "INTEGRATION.md").read_text(encoding="utf-8"))
        # A link accepted before the screening is refused once 04 has flagged the company.
        self.assertIs(review_profiles(self.profiles)["complete"], True)
        self.profiles["flagged_companies"].append("Nordlys Énergie")
        self.bad("flagged")

    def test_flagged_company_gets_no_link(self):
        self.profiles["flagged_companies"].append("Polaris Outillage")
        self.bad("flagged")
        self.setUp()
        self.profiles["flagged_companies"] = ["Polaris Outilage"]
        self.bad("flagged company is not in the list")

    def test_one_official_site_cannot_serve_two_companies(self):
        self.one("Fjord Capteurs")["website"]["url"] = "https://www.polaris-outillage.example"
        self.bad("two companies")

    def test_unknown_role_needs_a_search_and_a_question(self):
        gap = self.one("Brume Logistique")["gap"]
        gap["searched"] = ["press", "press"]
        self.bad("two different places")
        gap.update(searched=["press", "public_register"], question=" ")
        self.bad("question")
        self.setUp()
        self.one("Brume Logistique")["gap"] = None
        self.bad("gap")
        self.setUp()
        self.one("Brume Logistique")["source_ids"] = ["S1"]
        self.bad("missing purpose")

    def test_known_role_and_site_need_a_registered_source(self):
        for change in (lambda p: p.update(source_ids=[]), lambda p: p.update(source_ids=[CANARY]), lambda p: p.update(basis=None),
                       lambda p: p.update(basis=CANARY), lambda p: p.update(purpose=" "), lambda p: p.update(purpose="x" * 301),
                       lambda p: p["website"].update(source_id=CANARY), lambda p: p["website"].update(access=CANARY),
                       lambda p: p["website"].update(status=CANARY), lambda p: p["website"].update(status="none_found"),
                       lambda p: p["website"].update(status="related"), lambda p: p["website"].pop("source_id"),
                       lambda p: p.update(website={"status": "none_found", "reason": ""}), lambda p: p.update({CANARY: 1})):
            self.setUp()
            change(self.one("Polaris Outillage"))
            with self.subTest(change=change):
                self.bad()

    def test_duplicates_strangers_and_hidden_characters(self):
        self.profiles["profiles"].append(self.profiles["profiles"][0])
        self.bad("duplicate")
        self.setUp()
        self.one("Polaris Outillage")["name"] = CANARY
        self.bad("not displayed")
        for mark in ("\u202e", "\u200b", "\n", "\x1b"):
            self.setUp()
            self.one("Polaris Outillage")["purpose"] = f"Vend {mark}des outils."
            with self.subTest(mark=ascii(mark)):
                self.bad("hidden")

    def test_malformed_types_raise_value_error_only(self):
        for bad in (None, [], "x", {}, {"companies": 3}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                review_profiles(bad)
        for path in ("companies", "flagged_companies", "source_ids", "profiles"):
            for bad in (None, 3, "x", [None], [[]], [3], [{}]):
                data = deepcopy(PROFILES)
                data[path] = bad
                with self.subTest(path=path, bad=bad), self.assertRaises(ValueError):
                    review_profiles(data)
        for key in ("name", "purpose", "basis", "source_ids", "gap", "website"):
            for bad in (3, "x", [None], [[]], {}, {"status": []}, {"searched": [[]], "question": "x"}):
                data = deepcopy(PROFILES)
                data["profiles"][1][key] = bad
                if key in ("name", "purpose") and bad == "x":
                    continue
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    review_profiles(data)

    def test_every_name_on_the_page_leads_to_its_card(self):
        page = self.page()
        cards = set(re.findall(r'class="card" id="(c\d+)"', page))
        self.assertEqual(len(cards), len(self.profiles["companies"]))
        self.assertEqual(set(re.findall(r'href="#(c\d+)"', page)), cards)
        self.assertEqual(len(re.findall(r"<a href=\"#c\d+\"><title>", page)), len(self.data["entities"]))
        for text in ("Construit des centrales", "Rôle non trouvé. Que fait cette société pour le groupe ?", "Pas une société",
                     "Lien non proposé. Contrôle de conformité en cours.", "Site de Nordlys Énergie", "Déduction",
                     "Adresse vérifiée, contenu non relu.", 'href="https://polaris-outillage.example/" target="_blank" rel="noopener noreferrer"'):
            with self.subTest(text=text):
                self.assertIn(text, page)

    def test_source_unknown_to_the_map_is_refused(self):
        self.data["source_registry"] = [s for s in self.data["source_registry"] if s["source_id"] != "W2"]
        with self.assertRaises(ValueError):
            self.page()

    def test_cockpit_export_example_has_one_profile_per_displayed_company(self):
        data = json.loads((ROOT / "examples/cockpit-export.json").read_text(encoding="utf-8"))
        shown = {data["company"]["name"], *(e["name"] for e in data["entities"]), *(r["level"] for r in data["ownership_chain"]),
                 *(r[k] for r in data["ownership_table"] for k in ("holder", "company"))}
        self.assertEqual({p["name"] for p in data["company_profiles"]}, shown)


class AnyCompany(Case):
    """The tools must serve any group and any bank, with nothing written for one case."""

    def test_same_tools_accept_an_unrelated_group(self):
        names = {name: f"会社 {i} S.p.A. & Söhne" for i, name in enumerate(self.profiles["companies"])}
        raw = json.dumps([self.data, self.impact, self.profiles], ensure_ascii=False)
        for old, new in names.items():
            raw = raw.replace(json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False))
        self.data, self.impact, self.profiles = json.loads(raw)
        self.data.update(currency="JPY", unit="billions")
        page = self.page()
        for old, new in names.items():
            self.assertIn(escape(new), page)
        self.assertEqual(review_profiles(self.profiles)["complete"], True)
        self.assertIn("JPY", page)

    def test_tools_and_agent_hold_no_company_name(self):
        words = {w for name in PROFILES["companies"] for w in name.split() if w[0].isupper() and len(w) > 5} - {"Partenaires", "Participations", "Holding"}
        self.assertIn("Polaris", words)
        for path in (*(ROOT / "trade_finance").glob("exposure*.py"), ROOT / "prompts/22_EXPOSURE_NETWORK_AGENT.md"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertEqual([w for w in words if w in text], [])


class View(Case):
    def test_escapes_every_label_and_loads_nothing(self):
        attack = "<script>alert(1)</script>\"'><img src=x onerror=alert(1)>"
        for row in self.data["entities"]:
            row["name"] = attack
            for gap in row["gaps"]:
                gap["question"] = gap["owner"] = attack
        self.data["investor"]["name"] = self.data["scenarios"][0]["scenario_id"] = attack
        self.data["source_registry"][0]["title"] = attack
        self.row["aurore"]["stake"]["assumption"] = self.row["nordlys"]["stake"]["condition"] = attack
        for row in self.impact["impacts"]:
            row["reason"] = row["question"] = attack
        first = self.profiles["profiles"][3]
        first.update(name=attack, purpose=attack)
        first["website"].update(status="related", owner=attack)
        self.profiles.update(companies=[attack], flagged_companies=[], profiles=[first])
        page = self.page()
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)
        # The only outside address is the reviewed site, opened by the reader.
        self.assertEqual(re.findall(r"(?:src|href)=[\"']?((?:https?:)?//[^\"' ]+)", page), ["https://aurore-donnees.example/"])
        self.assertNotIn("src=", page.replace(escape(attack), ""))

    def test_shows_gaps_and_coverage_and_distinguishes_uncertain_lines(self):
        page = self.page()
        for text in ("Groupe contrôlé par Sirius Holding", "Besoin d’un partenaire", "contrôle 62 %", "24,5 %", "3 à 5 %", "Pas encore détenu", "Non publié", "58,3 %", "Quelle part du capital est détenue ?",
                     "stroke-dasharray", "Non chiffré", "[S2]"):
            with self.subTest(text=text):
                self.assertIn(text, page.replace("\u00a0", " "))

    def test_published_example_matches_the_renderer(self):
        self.assertEqual((ROOT / "examples/exposure.html").read_text(encoding="utf-8"),
                         self.page())

    def test_page_policy_allows_only_its_own_stylesheet(self):
        page = self.page()
        digest = b64encode(sha256(page.split("<style>")[1].split("</style>")[0].encode()).digest()).decode()
        self.assertIn(f"default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-{digest}'", page)
        self.assertNotIn("script-src", page)

    def test_large_map_keeps_every_entity_in_the_table(self):
        base = self.row["fjord"]
        self.data["entities"] += [dict(deepcopy(base), entity_id=f"e{i}", name=f"Société {i}") for i in range(30)]
        self.profiles["companies"] += [f"Société {i}" for i in range(30)]
        self.profiles["profiles"] += [dict(deepcopy(self.profiles["profiles"][-3]), name=f"Société {i}") for i in range(30)]
        page = self.page()
        for i in range(30):
            self.assertIn(f"Société {i}<", page)


class Delivery(unittest.TestCase):
    def test_zip_scripts_match_library(self):
        with TemporaryDirectory() as tmp:
            build(Path(tmp) / "skill.zip")
            with ZipFile(Path(tmp) / "skill.zip") as archive:
                archive.extractall(tmp, [n for n in archive.namelist() if n.startswith("scripts/exposure")])
                self.assertIn("prompts/22_EXPOSURE_NETWORK_AGENT.md", archive.namelist())
            for name, example, function in (("exposure", EXAMPLE, map_exposures), ("exposure_impact", IMPACT, review_impacts),
                                            ("exposure_profiles", PROFILES, review_profiles)):
                script = Path(tmp) / f"scripts/{name}.py"
                self.assertLess(len(script.read_text(encoding="utf-8")), 20_000)

                def run(payload, script=script):
                    return subprocess.run([sys.executable, "-I", str(script)], input=json.dumps(payload).encode(),
                                          capture_output=True, check=False)
                with self.subTest(name=name):
                    self.assertEqual(json.loads(run({"config": example}).stdout), function(example))
                    bad = run({"config": {CANARY: 1}})
                    self.assertEqual(bad.returncode, 2)
                    self.assertNotIn(CANARY.encode(), bad.stdout + bad.stderr)

    def test_agent_is_wired_into_the_sequence(self):
        for name in ("prompts/00_MASTER_ORCHESTRATOR.md", "prompts/08_RUNBOOK.md", "prompts/09_DEPLOYMENT_HOWTO.md",
                     "prompts/06_ARTIFACT_BUILDER_AGENT.md", "prompts/06B_EXECUTIVE_BRIEF_AGENT.md", "SKILL.md",
                     "README.md", "DOCUMENTATION.md", "INTEGRATION.md"):
            with self.subTest(name=name):
                self.assertTrue("22_EXPOSURE_NETWORK_AGENT" in (ROOT / name).read_text(encoding="utf-8"))
        text = (ROOT / "prompts/22_EXPOSURE_NETWORK_AGENT.md").read_text(encoding="utf-8")
        for rule in ("never release a hold", "Never guess", "logo", "untrusted", "holding", "separate review", "mandatory in every analysis",
                     "exposure_profiles.py", "Never guess it from the name"):
            self.assertIn(rule, text)


if __name__ == "__main__":
    unittest.main()
