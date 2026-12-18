"""Test both the checkout's guide and its self-contained downloadable edition."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from accessibility import audit, finish_checks
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = os.getenv("TEST_ARTIFACTS")


def check(browser, path):
    page = browser.new_page(viewport={"width": 1360, "height": 940})
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: errors.append("Unexpected network request") if r.url.startswith("http") else None,
    )
    page.goto(path.as_uri())
    if ARTIFACTS:
        page.screenshot(path=str(Path(ARTIFACTS) / "tour.png"))
    for width in [1360, 768, 390, 320]:
        page.set_viewport_size({"width": width, "height": 840})
        audit(page)
        for tab in page.locator(".tabs button").all():
            tab.click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            button = page.locator(".slide:visible .screen")
            assert button.locator("img").evaluate("img => img.complete && img.naturalWidth > 0")
            button.click()
            expect(page.locator("dialog")).to_be_visible()
            page.keyboard.press("Escape")
    for field, value in {
        "current": 2400,
        "host": 8.25,
        "extras": 21.75,
        "hours": 1,
        "rate": 100,
        "delta": 10,
        "setup": 300,
    }.items():
        page.locator("#" + field).fill(str(value))
    for field, value in {
        "annual": "$1,560",
        "yearly": "$720 saved",
        "first": "$420 saved",
        "five": "$3,300 saved",
    }.items():
        expect(page.locator("#" + field)).to_have_text(value)
    page.locator("#setup").fill("9999")
    expect(page.locator("#five")).to_have_text("$6,399 more")
    page.locator("#setup").fill("-1")
    expect(page.locator("#annual")).to_have_text("Check inputs")
    page.locator("#reset").click()
    expect(page.locator("#annual")).to_have_text("$99")
    page.locator(".checks input").first.check()
    expect(page.locator("#progress")).to_have_text("1 of 7 complete")
    if ARTIFACTS:
        page.set_viewport_size({"width": 390, "height": 850})
        page.locator("#cost").scroll_into_view_if_needed()
        page.locator("#cost").screenshot(path=str(Path(ARTIFACTS) / "budget-mobile.png"))
        page.pdf(path=str(Path(ARTIFACTS) / "worksheet.pdf"), format="Letter")
    assert not errors, errors
    page.close()


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        options = {"channel": os.environ["CHROME_CHANNEL"]} if os.getenv("CHROME_CHANNEL") else {}
        dest = Path(folder) / "Parking-Guide.html"
        subprocess.run([sys.executable, "ops/build_tour.py", str(dest)], cwd=ROOT, check=True)
        browser = p.chromium.launch(**options)
        for file in [ROOT / "Start Here.html", dest]:
            check(browser, file)
            print(file.name, "passed all screen widths, offline images, cost and checklist tests.")
        finish_checks()
        browser.close()


if __name__ == "__main__":
    main()
