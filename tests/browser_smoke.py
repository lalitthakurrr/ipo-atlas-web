"""Exercise the deployed entry point with two independent browser workspaces."""

import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import requests
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def check_laptop_layout(page, base):
    # Exercise the Apple shortcut hint even when CI runs on another OS.
    page.add_init_script("""
        Object.defineProperty(navigator, 'platform', {get: () => 'MacIntel'});
        Object.defineProperty(navigator, 'userAgentData', {get: () => undefined});
    """)
    page.goto(base)
    expect(page.locator("main h1")).to_have_text("Market overview")
    expect(page.locator(".search-trigger kbd")).to_have_text("⌘ K")
    page.keyboard.press("Meta+k")
    expect(page.locator("#globalQuery")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).to_be_hidden()
    page.keyboard.press("Control+k")
    expect(page.locator("#globalQuery")).to_be_focused()
    page.keyboard.press("Escape")

    for width, height, gap in [
        (1280, 720, 20), (1440, 900, 20), (1512, 982, 20), (1728, 1117, 20),
        (960, 620, 16), (390, 750, 12),
    ]:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth")
        gaps = page.evaluate("""() => {
            const box = (selector) => document.querySelector(selector).getBoundingClientRect();
            return [
                box('.feature-grid').top - box('.stats').bottom,
                box('#tracker').top - box('.feature-grid').bottom,
                box('#tracker + .grid2').top - box('#tracker').bottom,
                box('.stat + .stat').left - box('.stat').right,
            ];
        }""")
        assert all(abs(value - gap) < 1 for value in gaps), (width, gaps)
        if width == 960:
            box = page.locator("#sidebar .workspace").bounding_box()
            assert box["y"] + box["height"] <= height + 1
    menu = page.locator(".mobile-menu")
    expect(page.locator("#sidebar")).to_be_hidden()
    menu.click()
    expect(menu).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#navigation .active")).to_be_focused()
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()
    expect(menu).to_have_attribute("aria-expanded", "false")


def check_custom_feed(page, base):
    source = "https://disclosures.example/issuer"
    issuer = {
        "id": "issuer-a", "name": "Sample Issuer", "status": "Open",
        "board": "Mainboard", "provider": "Example Feed", "source": source,
        "secondarySource": "https://analysis.example/issuer",
        "history": [], "strengths": ["Renewed customer contracts"],
        "subscriptions": {"Retail": 1.5},
        "financials": [
            ["Period ended", "31 Mar 2025", "31 Mar 2026", "30 Sep 2026"],
            ["Total Income", "100", "125", "60"],
            ["Profit After Tax", "2", "4", "-1"],
        ],
    }
    page.route("**/api/market", lambda route: route.fulfill(json={
        "issues": [issuer], "asOf": "2026-11-30T08:00:00+05:30", "source": source,
    }))
    page.goto(base + "/#issue/issuer-a")
    expect(page.get_by_text("Total Income rose 25%", exact=False)).to_be_visible()
    expect(page.get_by_text("ended 30 Sep 2026, recorded", exact=False)).to_be_visible()
    expect(page.get_by_role("link", name="analysis.example").first).to_be_visible()
    expect(page.get_by_text("Groww", exact=False)).to_have_count(0)
    page.get_by_role("button", name="Market", exact=True).click()
    expect(page.get_by_role("heading", name="Subscription demand")).to_be_visible()
    expect(page.get_by_role("link", name="analysis.example")).to_be_visible()
    page.goto(base + "/#compare")
    row = page.get_by_role("row").filter(has_text="Annual figures as of")
    expect(row).to_contain_text("31 Mar 2026")


def run():
    with tempfile.TemporaryDirectory(prefix="atlas-browser-") as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        engine = os.getenv("ATLAS_TEST_BROWSER", "chromium")
        use_tls = engine == "webkit"
        base = f"{'https' if use_tls else 'http'}://localhost:{port}"
        env = {
            **os.environ,
            "IPO_DATA_DIR": directory,
            "IPO_SOURCE": "publishers",
            "IPO_AUTO_REFRESH": "0",
            "IPO_ENV": "production",
            "PORT": str(port),
            "HOST": "127.0.0.1",
        }
        command = [sys.executable, "app.py"]
        cert = True
        if use_tls:
            # WebKit requires HTTPS for the production workspace cookie, including on localhost.
            cert = str(Path(directory) / "localhost.crt")
            key = str(Path(directory) / "localhost.key")
            openssl = os.getenv("ATLAS_OPENSSL") or shutil.which("openssl")
            if not openssl:
                raise RuntimeError("Set ATLAS_OPENSSL to an OpenSSL executable for the WebKit check.")
            subprocess.run([
                openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                "-keyout", key, "-out", cert,
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            command = [
                sys.executable, "-m", "flask", "--app", "app", "run", "--no-reload",
                "--host", "127.0.0.1", "--port", str(port), "--cert", cert, "--key", key,
            ]
        server = subprocess.Popen(command, env=env, cwd=ROOT, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL if use_tls else None)
        try:
            for _ in range(100):
                try:
                    if requests.get(base + "/healthz", timeout=0.5, verify=cert).ok:
                        break
                except requests.RequestException:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Preview did not become ready.")
            with sync_playwright() as ui:
                browser_type = {"webkit": ui.webkit, "chromium": ui.chromium}[engine]
                chrome = os.getenv("ATLAS_TEST_CHROME") if engine == "chromium" else None
                browser = browser_type.launch(executable_path=chrome)
                desktop = browser.new_context(viewport={"width": 1440, "height": 960}, ignore_https_errors=use_tls)
                mobile = browser.new_context(viewport={"width": 390, "height": 844}, ignore_https_errors=use_tls)
                a, b = desktop.new_page(), mobile.new_page()
                errors = []
                for p in [a, b]:
                    p.on("pageerror", lambda err: errors.append(str(err)))
                a.goto(base)
                expect(a.locator("main h1")).to_have_text("Market overview")
                a.locator(".market-table .save-button").first.click()
                expect(a.locator(".save-button.saved").first).to_be_visible()
                a.locator(".avatar").click()
                a.locator('[data-action="issueWorkspaceKey"]').click()
                key = a.locator("#newKey").input_value()
                a.locator('[data-action="close"]').last.click()
                a.goto(base + "/#documents")
                a.locator("#fileUpload").set_input_files(
                    {
                        "name": "Portfolio research.txt",
                        "mimeType": "text/plain",
                        "buffer": b"Our business model includes manufacturing specialty components. We depend on key suppliers, and disruptions could adversely affect our financial performance.",
                    }
                )
                try:
                    expect(a.locator("main h1")).to_have_text(
                        "Portfolio research.txt", timeout=15000
                    )
                except AssertionError:
                    if a.locator("#uploadStatus").count():
                        print("Upload status:", a.locator("#uploadStatus").inner_text())
                    raise
                private = a.url
                b.goto(base + "/#documents")
                expect(b.locator("main h1")).to_have_text("Document lab")
                expect(
                    b.get_by_text("Portfolio research.txt", exact=True)
                ).to_have_count(0)
                b.goto(private)
                expect(
                    b.get_by_text("Unable to open this resource", exact=True)
                ).to_be_visible()
                b.locator(".avatar").click()
                b.locator('[data-action="openWorkspaceForm"]').click()
                b.locator('input[name="key"]').fill(key)
                b.locator("#restoreWorkspace button").click()
                expect(b.locator("main h1")).to_have_text("Watchlist")
                expect(b.locator(".market-table tbody tr")).to_have_count(1)
                b.goto(private)
                expect(b.locator("#pageText")).to_contain_text("manufacturing")
                b.locator('[data-action="deleteDocForm"]').click()
                b.locator('[data-action="deleteDoc"]').click()
                expect(b.locator("main h1")).to_have_text("Document lab")
                a.goto(base + "/#calendar")
                # Navigate to a recorded filing month so this check works with an older seed.
                snap = requests.get(base + "/api/market", timeout=3, verify=cert).json()
                key = a.evaluate("S.watch[0]")
                issue = next(r for r in snap["issues"] if r["id"] == key)
                month = issue["open"][:7]
                a.evaluate("(month)=>{S.calMonth=month;render()}", month)
                a.locator('[data-action="calScope"]').click()
                with a.expect_download() as result:
                    a.locator('[data-action="exportCalendar"]').click()
                content = Path(result.value.path()).read_bytes()
                assert (
                    b"BEGIN:VCALENDAR" in content and b"DTSTART;VALUE=DATE:" in content
                )
                b.goto(base + "/#calendar")
                expect(b.locator(".cal-agenda")).to_be_visible()
                assert b.evaluate("innerWidth===document.documentElement.scrollWidth")
                a.goto(base + "/#compare")
                expect(
                    a.get_by_text("Annual profit after tax", exact=True)
                ).to_be_visible()
                a.goto(base + "/#overview")
                expect(a.get_by_text("Market changes", exact=True)).to_be_visible()
                screenshots = os.getenv("ATLAS_TEST_SCREENSHOTS")
                if screenshots:
                    capture = Path(screenshots)
                    capture.mkdir(parents=True, exist_ok=True)
                    a.screenshot(path=capture / "overview-desktop.png")
                    b.goto(base + "/#overview")
                    expect(b.locator("main h1")).to_have_text("Market overview")
                    b.screenshot(path=capture / "overview-mobile.png")
                check_laptop_layout(browser.new_page(device_scale_factor=2, ignore_https_errors=use_tls), base)
                check_custom_feed(browser.new_page(ignore_https_errors=use_tls), base)
                assert not errors, errors
                browser.close()
                print(f"Desktop, laptop and mobile {engine} workflows passed.")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    run()
