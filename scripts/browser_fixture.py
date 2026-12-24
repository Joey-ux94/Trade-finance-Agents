"""Serve a single test document from memory with the browser offline."""

from pathlib import Path

DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo.html"


def load_offline(browser, document, width):
    url = f"https://cockpit.invalid/{document.name}"
    page = browser.new_page(offline=True, service_workers="block", viewport={"width": width, "height": 940}, locale="fr-FR")
    errors, requests = [], []
    # Permit only the document under test, even if a future build adds a dependency.
    page.route("**/*", lambda route: route.fulfill(path=document, content_type="text/html; charset=utf-8") if route.request.url == url else route.abort())
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("request", lambda r: requests.append(r.url))
    page.goto(url)
    assert page.locator('meta[name="referrer"]').get_attribute("content") == "no-referrer"
    assert page.locator("script[src], [style], form, iframe, object, embed").count() == 0
    return page, errors, requests
