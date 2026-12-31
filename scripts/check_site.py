"""Browser smoke checks and previews for the GitHub Pages project site.
Run with Python 3.12 and Playwright Chromium installed.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site-previews"
OUT.mkdir(exist_ok=True)

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0),
                             partial(Handler, directory=str(ROOT / "docs")))
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}/"

try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width":1440,"height":1000},
                                  permissions=["clipboard-read","clipboard-write"])
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base)
        expect(page.locator("h1")).to_contain_text("Review Django")
        assert page.locator(".app-window img").evaluate(
            "(img) => img.complete && img.naturalWidth === 1280")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.screenshot(path=str(OUT / "desktop.png"), full_page=True)
        page.screenshot(path=str(OUT / "desktop-hero.png"))
        page.get_by_role("button", name="macOS / Linux").click()
        expect(page.locator("#install-command")).to_contain_text("python3 -m pip install")
        expect(page.locator("#scan-command")).to_contain_text("python3 -m django_deploylint")
        page.get_by_role("button", name="Copy installation command").click()
        expect(page.locator("#copy-status")).to_have_text("Command copied.")
        assert page.evaluate("navigator.clipboard.readText()") == page.locator("#install-command").inner_text()
        page.get_by_role("button", name="Windows").click()
        expect(page.locator("#install-command")).to_contain_text("py -m pip install")
        page.get_by_role("link", name="Try the live report").click()
        expect(page.locator(".metric strong").first).to_have_text("11")
        page.locator("#severity").select_option("high")
        expect(page.locator("#result-count")).to_have_text("2 of 11 shown")
        page.locator("#severity").select_option("all")
        page.locator("#search").fill("DDL035")
        expect(page.locator("#result-count")).to_have_text("1 of 11 shown")
        page.goto(base+"demo-comparison.html")
        expect(page.locator(".metric strong").nth(0)).to_have_text("6")
        expect(page.locator(".metric strong").nth(1)).to_have_text("0")
        page.locator("#compare-filter").select_option("different")
        assert not errors, errors
        ctx.close()
        mobile = browser.new_page(viewport={"width":390,"height":844}, is_mobile=True,
                                  has_touch=True, device_scale_factor=1)
        mobile.goto(base)
        expect(mobile.locator("h1")).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        mobile.screenshot(path=str(OUT / "mobile.png"), full_page=True)
        mobile.screenshot(path=str(OUT / "mobile-hero.png"))
        mobile.get_by_role("link",name="Install", exact=True).click()
        mobile.get_by_role("button",name="macOS / Linux").click()
        expect(mobile.locator("#scan-command")).to_contain_text("python3")
        browser.close()
        print("Website browser checks passed: desktop, mobile, install tabs, clipboard, sample report filters and comparison.")
finally:
    server.shutdown()
    server.server_close()
