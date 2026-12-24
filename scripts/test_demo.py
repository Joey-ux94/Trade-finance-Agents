"""Optional acceptance test. Requires Playwright and a Chromium browser."""

from shutil import which

from playwright.sync_api import sync_playwright

if __package__:
    from .browser_fixture import DEMO, load_offline
else:
    from browser_fixture import DEMO, load_offline


with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, executable_path=which("chromium"))
    for width in (320, 375, 430, 581, 801, 970, 1024, 1280, 1440):
        page, errors, requests = load_offline(browser, DEMO, width)
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        slider = page.get_by_role("slider")
        assert page.locator("#cash").inner_text() == "5 M€"
        for key, days in [("Home", 0), ("ArrowRight", 1), ("End", 15), ("ArrowLeft", 14)]:
            slider.press(key)
            assert page.locator("#reduction").inner_text() == str(days) + (" jour" if days == 1 else " jours")
            assert page.locator("#cash").inner_text() == f"{days} M€"
            assert page.locator("#cycle").inner_text() == f"{60 - days} j"
            assert page.locator("#dso").inner_text() == str(50 - days)
            assert page.locator(".hold").is_visible()
        page.get_by_role("link").click()
        assert page.url.endswith("#sources")
        assert page.locator("#sources").evaluate("(el) => el.getBoundingClientRect().top") < 920
        assert len(requests) == 1, requests
        assert not errors, errors
        print(f"{width}px passed")
        page.close()
    browser.close()
