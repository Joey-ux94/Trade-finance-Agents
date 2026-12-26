"""Optional browser regression check. Run with python3 -m scripts.test_cockpit."""

from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from scripts.browser_fixture import DEMO, load_offline
from trade_finance.v4 import demo, export
from trade_finance.committee import demo_case, brief
from trade_finance.committee_view import render_brief


def check_page(browser, document, width):
    page, errors, requests = load_offline(browser, document, width)
    fits = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    assert page.evaluate(fits)
    role = page.get_by_role("combobox", name="Lecture par métier")
    scenario = page.get_by_role("combobox", name="Scénario")
    assert role.locator("option").count() == 14
    assert "+16 M€" in page.locator("#scenarios").inner_text()
    scenario.press("End")
    assert "−15,5 M€" in page.locator("#scenarios").inner_text()
    assert "80 j" in page.locator("#scenarios").inner_text()
    for index in range(14):
        if index:
            role.press("ArrowDown")
        assert page.locator("#roles .panels>section:visible").count() == 1
        assert role.evaluate("(el) => el.selectedIndex") == index
        assert "suspendue" in page.locator(".notice").inner_text()
        assert "suspendues" in page.locator("#draw").inner_text()
        assert page.evaluate(fits)
    board = page.locator("#direction")
    assert "Lever d’abord les réserves" in board.inner_text()
    assert "à ne jamais remettre au client" in board.inner_text()
    assert "−5 M€" in board.inner_text()
    page.locator("#files summary").first.press("Enter")
    assert "Pièces attendues" in page.locator("#files").inner_text()
    assert "p. 24" in page.locator("#files").inner_text()
    assert page.evaluate(fits)
    page.locator("#draw summary").press("Enter")
    assert "0,25 %" in page.locator("#draw").inner_text()
    page.get_by_text("Entreprises retenues et exclusions").press("Enter")
    assert "peer-4" in page.locator("#cash").inner_text()
    assert page.evaluate(fits)
    page.get_by_role("link", name="Sources").click()
    assert page.url.endswith("#sources")
    assert page.locator("#sources").get_by_text("Échéance ⟦U+0009⟧2025").count() == 1
    assert len(requests) == 1 and not errors, (requests, errors)
    print(f"{width}px passed")
    page.close()


def check_demo(browser, document):
    page, errors, requests = load_offline(browser, document, 375)
    slider = page.get_by_role("slider")
    slider.press("Home")
    assert page.locator("#cash").inner_text() == "0 M€"
    slider.press("End")
    assert page.locator("#cash").inner_text() == "15 M€"
    assert len(requests) == 1 and not errors, (requests, errors)
    page.close()
    print("Static demo passed")


def check_briefs(browser, folder):
    for audience in ("md", "ceo"):
        document = folder / f"{audience}.html"
        document.write_text(render_brief(brief(demo_case(audience), audience), synthetic=True), encoding="utf-8")
        for width in (320, 390, 751, 1280):
            page, errors, requests = load_offline(browser, document, width)
            assert page.locator("script, a").count() == 0
            for card in page.locator("details").all():
                if not card.evaluate("node => node.open"):
                    card.locator("summary").press("Enter")
            body = page.locator("main").inner_text()
            if audience == "md":
                assert "Examiner en priorité O2" in body and "Suspendue" in body
            else:
                assert "S13" in body and "−2 M€" in body and "Managing Director" not in body
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
            assert len(requests) == 1 and not errors, (requests, errors)
            page.close()
        print(f"{audience} brief passed")


def main():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        folder = Path(tmp) / "trial"
        data = demo()
        data["review"]["source_registry"][0]["title"] = "Échéance \t2025"
        export(data, folder, bundle=True, synthetic=True)
        browser = pw.chromium.launch(executable_path=which("chromium"), headless=True)
        try:
            check_demo(browser, DEMO)
            check_briefs(browser, folder)
            for width in (320, 375, 430, 581, 661, 801, 930, 931, 1024, 1280, 1440):
                check_page(browser, folder / "cockpit.html", width)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
