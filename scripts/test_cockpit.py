"""Optional browser regression check. Run with python3 -m scripts.test_cockpit."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

from trade_finance.v4 import demo, export


def check_page(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 940}, locale="fr-FR")
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.goto(url)
    fits = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    assert page.evaluate(fits)
    role = page.get_by_role("combobox", name="Lecture par métier")
    scenario = page.get_by_role("combobox", name="Scénario")
    assert role.locator("option").count() == 10
    assert "+16 M€" in page.locator("#scenarios").inner_text()
    scenario.press("End")
    assert "−15,5 M€" in page.locator("#scenarios").inner_text()
    assert "80 j" in page.locator("#scenarios").inner_text()
    for index in range(10):
        if index:
            role.press("ArrowDown")
        assert page.locator("#roles .panels>section:visible").count() == 1
        assert role.evaluate("(el) => el.selectedIndex") == index
        assert "suspendue" in page.locator(".notice").inner_text()
        assert "suspendues" in page.locator("#draw").inner_text()
        assert page.evaluate(fits)
    page.locator("#draw summary").press("Enter")
    assert "0,25 %" in page.locator("#draw").inner_text()
    page.get_by_text("Entreprises retenues et exclusions").press("Enter")
    assert "peer-4" in page.locator("#cash").inner_text()
    assert page.evaluate(fits)
    page.get_by_role("link", name="Sources").click()
    assert page.url.endswith("#sources")
    assert requests == [url] and not errors, (requests, errors)
    print(f"{width}px passed")
    page.close()


def main():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        folder = Path(tmp) / "trial"
        export(demo(), folder, bundle=True, synthetic=True)
        handler = partial(SimpleHTTPRequestHandler, directory=folder)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/cockpit.html"
            browser = pw.chromium.launch(executable_path=which("chromium"), headless=True)
            try:
                for width in (320, 375, 430, 581, 661, 801, 930, 931, 1024, 1280, 1440):
                    check_page(browser, url, width)
            finally:
                browser.close()
                server.shutdown()


if __name__ == "__main__":
    main()
