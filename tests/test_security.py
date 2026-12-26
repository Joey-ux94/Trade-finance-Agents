"""Defensive acceptance criteria on synthetic data and temporary files."""

import json
import os
import re
import stat
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from scripts import build_skill
from scripts.replay_public import _read_export
from trade_finance.challenge import challenge
from trade_finance.contract import schema_text
from trade_finance.intake import SEC_BYTES, load_json
from trade_finance.review import review
from trade_finance.v4 import assess, demo, export


class InputPolicyTests(unittest.TestCase):
    def test_numeric_and_structural_boundaries(self):
        for value in (b"7" * 65, b"1e101", b"1e-101", b"[" * 33 + b"]" * 33):
            with self.subTest(value=value), self.assertRaises(ValueError):
                load_json(value)
        self.assertEqual(load_json(b"4.0"), 4)
        self.assertEqual(str(load_json(b"123456789012345.000001")), "123456789012345.000001")
        # Structural punctuation inside a quoted field is data.
        literal = ('"\\,[]{}' * 40) + " (résumé)"
        self.assertEqual(load_json(json.dumps([literal]).encode()), [literal])
        with self.assertRaisesRegex(ValueError, "structure"), patch("json.loads") as decode:
            load_json(b"[0" + b",0" * 100_000 + b"]")
        decode.assert_not_called()

    def test_invisible_direction_overrides_and_invalid_unicode_are_rejected(self):
        data = demo()
        source = data["review"]["source_registry"][0]
        for marker in ("\u0000", "\u202e", "\u2066", "\ud800", "\u009b"):
            source["title"] = "Source" + marker + "test"
            with self.subTest(marker=repr(marker)), self.assertRaises(ValueError):
                assess(data)
        source["title"] = "États financiers\t2025 — تقرير"
        self.assertEqual(assess(data)["sources"][0]["title"], source["title"])

    def test_origin_capitalisation_does_not_increase_independence(self):
        case = demo()["review"]
        first, second = case["source_registry"]
        second["origin_id"] = first["origin_id"].upper()
        self.assertEqual(review(case)["decisions"][0]["independent_origins"], 1)
        case["opportunity_pipeline"][0]["score"] = 5
        with self.assertRaises(ValueError):
            review(case)

    def test_stale_review_or_changed_compliance_must_be_rechecked(self):
        case = demo()
        packet = case["review"]
        result = review(packet)
        for change in (dict(disposition="human_review", missing_check=False,
                            compliance_status="conditional_routine"),
                       dict(independent_origins=3), dict(missing_check=1), dict(extra=True)):
            edited = deepcopy(result)
            edited["decisions"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                challenge(packet, edited, case["controls"])
        packet["source_registry"][0]["legal_status_estimate"] = "Unverified"
        with self.assertRaises(ValueError):
            challenge(packet, result, case["controls"])


class PublicRepositoryTests(unittest.TestCase):
    """Everything here is public. A client file, a contact or a private path must fail before it is published."""

    ROOT = Path(__file__).resolve().parents[1]
    PRIVATE = re.compile(
        r"[A-Za-z0-9._%+-]+@(?!(?:[a-z0-9-]+\.)*example(?:\.(?:com|org|net))?\b)[A-Za-z0-9-]+\.[A-Za-z]{2,}"
        r"|/(?:home|Users)/(?!runner)[A-Za-z0-9._-]+|[A-Z]:\\\\?Users"
        r"|\b[A-Z]{2}[0-9]{2}(?: ?[A-Z0-9]{4}){4,7}\b|(?:\+|\b00)[1-9][0-9](?:[ .-]?[0-9]){8,10}\b")

    def files(self):
        for folder in ("", "examples", "prompts", "schemas", "scripts", "tests", "trade_finance", "templates"):
            yield from (p for p in (self.ROOT / folder).iterdir()
                        if p.is_file() and p.suffix in (".md", ".py", ".json", ".html", ".txt", ".lock"))

    def test_no_contact_account_or_private_path(self):
        for bad in ("jean.dupont@banque.fr", "/home/jean/dossier", "/Users/jean", "FR76 3000 6000 0112 3456 7890 189", "+33 6 12 34 56 78"):
            with self.subTest(bad=bad):
                self.assertRegex(bad, self.PRIVATE)
        for path in self.files():
            if path.name == Path(__file__).name:
                continue
            with self.subTest(path=path.name):
                self.assertEqual(self.PRIVATE.findall(path.read_text(encoding="utf-8")), [])

    def test_office_templates_carry_no_author_or_company(self):
        for path in (self.ROOT / "templates").glob("*.[px][pl][ts]x"):
            with self.subTest(path=path.name), ZipFile(path) as archive:
                for name in (n for n in archive.namelist() if n.startswith("docProps/")):
                    text = archive.read(name).decode("utf-8")
                    found = re.findall(r"<(?:dc:creator|cp:lastModifiedBy|Company|Manager)>([^<]+)<", text)
                    self.assertLessEqual(set(found), {"Walnut Exporter"})


class FilePolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.output = self.root / "new"

    def test_template_integrity_fails_before_archive_processing_or_output(self):
        (self.root / "treasury.xlsx").write_bytes(b"synthetic unapproved template")
        with patch("trade_finance.office._TEMPLATES", self.root), patch("trade_finance.office.ZipFile") as archive:
            with self.assertRaisesRegex(ValueError, "integrity"):
                export(demo(), self.output, bundle=True)
            archive.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_release_builder_keeps_prior_version_on_failure(self):
        self.output.write_bytes(b"previous")
        with patch.object(build_skill.ZipFile, "writestr", side_effect=OSError("test")):
            with self.assertRaises(OSError):
                build_skill.build(self.output)
        self.assertEqual(self.output.read_bytes(), b"previous")
        self.assertEqual(list(self.root.iterdir()), [self.output])

    def test_replay_rejects_oversize_fixture_before_reading(self):
        with self.output.open("wb") as file:
            file.truncate(SEC_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "bounded"):
            _read_export(self.output)

    def test_only_bundled_schemas_and_checkout_files(self):
        with self.assertRaises(ValueError):
            schema_text("not-a-schema.json")
        with self.assertRaises(ValueError):
            build_skill.read(self.root / "test.md")

    @unittest.skipUnless(os.name == "posix", "POSIX permissions and symlinks")
    def test_no_follow_on_inputs_and_destinations(self):
        source = self.root / "source"
        source.write_bytes(b"{}")
        self.output.symlink_to(source)
        with patch.object(build_skill, "ROOT", self.root), self.assertRaises(ValueError):
            build_skill.read("new")
        with self.assertRaises(ValueError):
            build_skill.build(self.output)
        with self.assertRaises(ValueError):
            _read_export(self.output)
        self.assertEqual(source.read_bytes(), b"{}")
        link = self.root / "link"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            export(demo(), link / "case")
        self.assertFalse((self.root / "case").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_export_is_private_even_with_permissive_umask(self):
        previous = os.umask(0)
        try:
            export(demo(), self.output, bundle=True)
        finally:
            os.umask(previous)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        for path in self.output.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_interrupted_export_removes_only_new_files(self):
        opener = os.open

        def partial_write(path, flags, mode):
            if Path(path).name == "comite.pptx":
                raise OSError("test")
            return opener(path, flags, mode)

        with patch("trade_finance.v4.os.open", side_effect=partial_write), self.assertRaises(OSError):
            export(demo(), self.output, bundle=True)
        self.assertFalse(self.output.exists())
