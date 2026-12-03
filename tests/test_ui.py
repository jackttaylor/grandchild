"""Open every screen in a real browser (demo data) and check it draws without errors.

Needs Playwright:  pip install playwright && playwright install chromium
Skipped automatically if Playwright isn't installed.
"""

import os
import threading

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from grandchild.app import make_server  # noqa: E402

PAGES = {
    "overview": "Your computer could be running faster",
    "memory": "Memory (RAM)",
    "processor": "Processor (CPU)",
    "storage": "Safe ways to free up space",
    "startup": "Start-up programs",
    "restart": "Last restarted 23 days ago",
    "battery": "Ways to get more from each charge",
    "ease": "Make it easier to use",
    "settings": "Appearance",
}


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        kwargs = {}
        if os.environ.get("GRANDCHILD_CHROMIUM"):
            kwargs["executable_path"] = os.environ["GRANDCHILD_CHROMIUM"]
        b = p.chromium.launch(**kwargs)
        yield b
        b.close()


@pytest.fixture
def site(api):
    srv = make_server(api, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_every_page_draws(browser, site, scheme):
    page = browser.new_page(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.goto(site + "/#overview")
    page.wait_for_selector("text=Your computer could be running faster")
    assert page.evaluate("document.documentElement.dataset.theme") == scheme
    for name, text in PAGES.items():
        page.click(f"nav [data-page={name}]")
        page.wait_for_selector(f"text={text}")
    assert errors == []
    page.close()


def test_device_card_is_shown(browser, site):
    page = browser.new_page()
    page.goto(site)
    page.wait_for_selector("#device >> text=HP Pavilion 15-eh1000")
    assert "Serial number: 5CD1234XYZ" in page.inner_text("#device")
    page.close()


def test_fix_easy_things_with_undo(browser, site):
    page = browser.new_page()
    page.goto(site)
    page.click("text=Fix the easy things")
    page.wait_for_selector("#toast >> text=Switched off 4 start-up programs")
    page.click("#toast-undo")
    page.click("nav [data-page=startup]")
    page.wait_for_selector("text=4 of these are optional")
    page.close()


def test_switching_a_startup_program(browser, site):
    page = browser.new_page()
    page.goto(site + "/#startup")
    page.wait_for_selector("text=Start-up programs")
    page.click('[aria-label="Steam starts with Windows"]')
    page.wait_for_selector('[aria-label="Steam starts with Windows"][aria-checked="false"]')
    page.close()


def test_emptying_the_bin_asks_first(browser, site):
    page = browser.new_page()
    page.goto(site + "/#storage")
    page.click("button:has-text('Empty')")
    page.wait_for_selector("dialog >> text=This can't be undone.")
    page.click("#confirm-no")
    assert page.is_visible("button:has-text('Empty')")
    page.close()


def test_choosing_dark_theme_in_settings(browser, site):
    page = browser.new_page(color_scheme="light")
    page.goto(site + "/#settings")
    page.click("[data-act=theme][data-value=dark]")
    page.wait_for_function("document.documentElement.dataset.theme === 'dark'")
    page.close()
