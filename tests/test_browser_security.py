"""Inspect both offline HTML outputs as inert documents, without a browser or network."""

import base64
import hashlib
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

from trade_finance.report import render
from trade_finance.v4 import assess, demo


class _Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class BrowserSecurityTests(unittest.TestCase):
    def pages(self):
        path = Path(__file__).resolve().parents[1] / "examples/demo.html"
        yield "demo", path.read_text(encoding="utf-8")
        yield "report", render(assess(demo()))

    def test_policy_pins_only_the_exact_bundled_script_and_styles(self):
        for label, html in self.pages():
            with self.subTest(label=label):
                meta = [attrs for tag, attrs in _Page(html).elements if tag == "meta"]
                self.assertIn({"name": "referrer", "content": "no-referrer"}, meta)
                policy, = [m["content"] for m in meta if m.get("http-equiv") == "Content-Security-Policy"]
                rules = {}
                for rule in policy.split(";"):
                    name, value = rule.strip().split(maxsplit=1)
                    self.assertNotIn(name, rules)
                    rules[name] = value
                for name in ("default-src", "form-action", "object-src", "base-uri", "connect-src",
                             "frame-src", "worker-src", "script-src-attr", "style-src-attr"):
                    self.assertEqual(rules[name], "'none'")
                for tag in ("style", "script"):
                    self.assertLess(html.index(policy), html.index(f"<{tag}>"))
                    block, = re.findall(f"<{tag}>(.*?)</{tag}>", html, re.DOTALL)
                    digest = hashlib.sha256(block.encode("utf-8")).digest()
                    self.assertEqual(rules[tag + "-src"], "'sha256-" + base64.b64encode(digest).decode("ascii") + "'")

    def test_only_local_fragment_navigation_and_no_inline_handlers(self):
        for label, html in self.pages():
            with self.subTest(label=label):
                elements = _Page(html).elements
                ids = {attrs["id"] for _, attrs in elements if "id" in attrs}
                for tag, attrs in elements:
                    self.assertNotIn(tag, {"base", "link", "form", "object", "iframe", "embed"})
                    self.assertFalse({"src", "srcset", "style", "action", "formaction", "ping"} & attrs.keys())
                    self.assertFalse(any(key.startswith("on") for key in attrs))
                    if "href" in attrs:
                        self.assertEqual(tag, "a")
                        self.assertTrue(attrs["href"].startswith("#"))
                        self.assertIn(attrs["href"][1:], ids)

    def test_source_text_cannot_change_code_or_obscure_controls(self):
        result = assess(demo())
        original = render(result)
        result["sources"][0]["title"] = "Rapport <2025> & تقرير \u202eX\u2069\tY\u200b\ud800"
        page = render(result)
        page.encode("utf-8")
        self.assertIn("Rapport &lt;2025&gt; &amp; تقرير ⟦U+202E⟧X⟦U+2069⟧⟦U+0009⟧Y⟦U+200B⟧⟦U+D800⟧", page)
        self.assertIn("1 piste suspendue", page)
        self.assertEqual(_Page(original).elements, _Page(page).elements)
        for tag in ("style", "script"):
            pattern = f"<{tag}>(.*?)</{tag}>"
            self.assertEqual(re.findall(pattern, original, re.DOTALL), re.findall(pattern, page, re.DOTALL))
