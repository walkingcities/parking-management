"""Self-contained release smoke test. Only uses ephemeral local data and loopback."""

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

from accessibility import audit, finish_checks
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = os.environ.get("TEST_ARTIFACTS")


def capture(page, filename):
    if ARTIFACTS:
        page.screenshot(path=str(Path(ARTIFACTS) / filename), full_page=True)


def no_overlap(page):
    audit(page)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), page.title()
    assert page.evaluate("""[...document.querySelectorAll('.tabs a')].every(a =>
        a.getBoundingClientRect().width + 1 >= a.scrollWidth)"""), "Collapsed navigation"


def demo_settings_file(browser):
    """Export the pending setup before starting it, then feed the download to Django."""
    dist = ROOT / "demo" / "dist"
    expected = dict(
        format="walkingcities-1", kind="hoa", homes=5, capacity=1, hours=23, zones=["Visitor lot"]
    )
    if not (dist / "index.html").exists() and not os.environ.get("CI"):
        return json.dumps(expected).encode()
    page = browser.new_page(viewport={"width": 375, "height": 812})
    page.set_default_timeout(5000)
    for name in ("main.js", "main.css", "courtyard.svg", "favicon.svg", "index.html"):
        page.route(
            "http://127.0.0.1/practice/" + name + "*",
            lambda route, *, filename=name: route.fulfill(path=dist / filename),
        )
    page.goto("http://127.0.0.1/practice/index.html")
    page.get_by_role("button", name="Set up", exact=True).click()
    page.get_by_label("How many homes?").fill("5")
    page.get_by_role("button", name="Continue").click()
    page.get_by_label("Guest invitation limit in hours").fill("23")
    for area in ["Courtyard", "Garden gate", "North row"]:
        page.get_by_label(area).uncheck()
    page.get_by_label("Visitor lot").check()
    page.get_by_role("button", name="Continue").click()
    with page.expect_download() as download:
        page.get_by_role("button", name="Save settings").click()
    content = download.value.path().read_bytes()
    assert json.loads(content) == expected
    page.close()
    return content


def run(server, code):
    with sync_playwright() as p:
        options = {"channel": os.environ["CHROME_CHANNEL"]} if os.getenv("CHROME_CHANNEL") else {}
        browser = p.chromium.launch(**options)
        context = browser.new_context(viewport={"width": 1360, "height": 900})
        page = context.new_page()
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "response", lambda r: errors.append(f"HTTP {r.status}") if r.status >= 500 else None
        )

        def press(text):
            page.get_by_role("button", name=text).click()

        def link(text):
            target = page.locator("#property-nav").get_by_role(
                "link", name=text, exact=True, include_hidden=True
            )
            if target.count():
                if not target.is_visible():
                    page.get_by_role("button", name="Menu").click()
                    no_overlap(page)
                target.click()
            else:
                page.get_by_role("link", name=text, exact=True).click()

        def fill(name, value):
            page.locator(f'[name="{name}"]').first.fill(value)

        def title(text):
            expect(page.locator("h1").first).to_contain_text(text)
            no_overlap(page)

        page.goto(server)
        title("Parking made")
        capture(page, "start.png")
        press("Try a demo")
        title("Parking overview")
        capture(page, "dashboard.png")
        page.set_viewport_size({"width": 390, "height": 844})
        link("Patrol")
        fill("plate", "sample2")
        press("Look up plate")
        title("Valid permit")
        capture(page, "patrol.png")
        press("Log check")
        expect(page.get_by_role("status")).to_contain_text("Check recorded")
        press("Exit demo")
        started = time.perf_counter()
        link("Set up a property →")
        fill("setup", code)
        fill("name", "Example Manager")
        fill("email", "office@example.org")
        fill("password", secrets.token_urlsafe(32))
        press("Continue")
        title("Tell us")
        page.get_by_text("Use demo settings").click()
        page.set_input_files(
            'input[name="settings"]',
            {
                "name": "parking-settings.json",
                "mimeType": "application/json",
                "buffer": demo_settings_file(browser),
            },
        )
        press("Load settings")
        expect(page.get_by_text("Demo settings loaded.", exact=False)).to_be_visible()
        page.get_by_text("Homeowners association", exact=False).first.click()
        fill("name", "Juniper Walk")
        page.select_option("#id_tz", "America/New_York")
        fill("region", "NY")
        fill("contact", "Front desk · office@example.org")
        capture(page, "property.png")
        page.get_by_text("Add a parking map").click()
        fill("map_url", "https://example.org/parking")
        press("Continue")
        title("Set the parking rules")
        expect(page.locator("#id_guest_hours")).to_have_value("23")
        expect(page.locator("#id_areas")).to_have_value("Visitor lot")
        fill("areas", "West garden\nVisitor court, 8")
        for checkbox in page.locator("input[name=patrol_days]").all():
            checkbox.check()
        press("Continue")
        title("Add your households")
        expect(page.locator("#id_labels")).to_have_value(
            "\n".join(f"Home {i}" for i in range(101, 106))
        )
        fill("labels", "")
        page.set_input_files(
            "#id_upload",
            {
                "name": "residences.csv",
                "mimeType": "text/csv",
                "buffer": (
                    "unit,ignore\n"
                    + "".join(f"Suite {i},unused\n" for i in range(101, 162))
                    + "Suite 101,unused\n"
                ).encode(),
            },
        )
        press("Preview import")
        title("Ready to open")
        expect(page.get_by_text("61 new households")).to_be_visible()
        expect(page.get_by_text("Duplicate rows skipped", exact=False)).to_be_visible()
        press("Create property")
        title("Your launch kit")
        home_code = page.locator("#cards code").first.inner_text()
        resident_url = page.locator("#sign .url").inner_text()
        # Use Chromium print media to ensure a public sign cannot contain private cards.
        page.emulate_media(media="print")
        expect(page.locator("#cards")).to_be_hidden()
        expect(page.locator("#sign")).to_be_visible()
        page.evaluate("document.body.dataset.print='cards'")
        expect(page.locator("#cards")).to_be_visible()
        expect(page.locator("#sign")).to_be_hidden()
        if ARTIFACTS:
            page.pdf(path=str(Path(ARTIFACTS) / "cards.pdf"), format="Letter")
            page.evaluate("document.body.dataset.print='sign'")
            page.pdf(path=str(Path(ARTIFACTS) / "sign.pdf"), format="Letter")
        page.evaluate("delete document.body.dataset.print")
        page.emulate_media(media="screen")
        resident = browser.new_page(viewport={"width": 360, "height": 800})
        resident.set_default_timeout(4000)
        resident.goto(resident_url)
        no_overlap(resident)
        capture(resident, "resident.png")
        resident.get_by_label("Household code").fill(home_code)
        resident.get_by_role("button", name="Continue").click()
        resident.get_by_text("Register a vehicle").click()
        resident.get_by_label("License plate").fill("Jun 123")
        resident.get_by_label("I understand").check()
        resident.get_by_role("button", name="Confirm permit").click()
        expect(resident.get_by_text("JUN123")).to_be_visible()
        no_overlap(resident)
        capture(resident, "permit.png")
        expect(resident.get_by_role("link", name="Parking map")).to_have_attribute(
            "href", "https://example.org/parking"
        )
        resident.get_by_text("Add an expiry reminder").click()
        with resident.expect_download() as saved:
            resident.get_by_text("Download calendar file").click()
        reminder = saved.value.path().read_bytes()
        assert b"TRIGGER:-PT15M" in reminder and b"JUN123" not in reminder
        if ARTIFACTS:
            (Path(ARTIFACTS) / "test-calendar.ics").write_bytes(reminder)
        link("Patrol")
        fill("plate", "JUN123")
        press("Look up plate")
        title("Valid permit")
        print(
            f"Clean mobile setup, CSV, launch kit, resident permit and staff check: {time.perf_counter() - started:.1f}s of automated browser time."
        )
        resident.get_by_text("Schedule another vehicle").click()
        resident.get_by_label("License plate").fill("Jun 124")
        resident.get_by_label("Start at the next opening").check()
        resident.get_by_label("I understand").check()
        resident.get_by_role("button", name="Confirm permit").click()
        expect(resident.get_by_text("Scheduled", exact=True)).to_be_visible()
        expect(resident.get_by_text("Active", exact=True)).to_be_visible()
        press("Log check")
        fill("plate", "Miss999")
        press("Look up plate")
        title("No active permit")
        page.get_by_text("Report an incident instead").click()
        fill("notes", "Test visit in the courtyard")
        page.check("#id_verified")
        page.check("#id_delivered")
        page.set_input_files(
            "#id_image",
            {"name": "test.png", "mimeType": "image/png", "buffer": resident.screenshot()},
        )
        press("Record incident")
        expect(page.get_by_role("status")).to_contain_text("recorded")
        link("Incidents")
        page.locator(".case-link").first.click()
        expect(page.locator("img.evidence")).to_be_visible()
        fill("decision", "Supervisor reviewed evidence")
        press("Save review")
        expect(page.get_by_text("Reviewed", exact=True)).to_be_visible()
        page.set_viewport_size({"width": 1280, "height": 920})
        link("Reports")
        expect(page.get_by_text("Vehicle checks", exact=True)).to_be_visible()
        expect(page.get_by_text("No full scheduled patrol days", exact=False)).to_be_visible()
        capture(page, "report.png")
        page.get_by_text("Download a property archive").click()
        page.get_by_label("Include private evidence photos").check()
        page.get_by_label("I will keep this unencrypted").check()
        with page.expect_download() as downloaded:
            press("Download private ZIP")
        with ZipFile(downloaded.value.path()) as archive:
            assert archive.testzip() is None
            assert len([n for n in archive.namelist() if n.endswith(".jpg")]) == 1
            assert b"JUN123" in archive.read("permits.csv")
            assert home_code.encode() not in archive.read("homes.csv")
        page.get_by_role("link", name="Review day").first.click()
        title("Review a patrol day")
        page.locator("#id_outcome").select_option("checked")
        fill("note", "Synthetic review for the board report")
        press("Save shift review")
        expect(
            page.get_by_text("Synthetic review for the board report", exact=True)
        ).to_be_visible()
        link("Settings")
        title("Property settings")
        expect(page.locator("#id_areas")).to_have_value("West garden\nVisitor court, 8")
        press("Save property settings")
        expect(page.get_by_role("status")).to_contain_text("Rules updated")
        page.get_by_label("Staff account").click()
        link("My properties")
        link("+ Add property")
        page.get_by_text("Apartments", exact=False).first.click()
        fill("name", "Pine Apartments")
        page.select_option("#id_tz", "Europe/London")
        fill("region", "UK")
        fill("contact", "Example reception")
        press("Continue")
        expect(page.locator("#id_capacity")).to_have_value("2")
        press("Continue")
        page.get_by_text("Numbered units?", exact=False).click()
        page.locator("#unit-prefix").fill("Flat ")
        page.locator("#unit-start").fill("001")
        page.locator("#unit-end").fill("002")
        press("Add to list")
        expect(page.locator("#id_labels")).to_have_value("Flat 001\nFlat 002")
        press("Preview import")
        press("Create property")
        title("Your launch kit")
        expect(page.get_by_text("Pine Apartments").first).to_be_visible()
        link("Households")
        expect(page.get_by_text("Flat 001")).to_be_visible()
        expect(page.get_by_text("Suite 101")).to_have_count(0)
        page.set_viewport_size({"width": 320, "height": 800})
        link("Bring over permits")
        title("Bring over")
        start = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=2)
        end = start + timedelta(hours=12)
        page.set_input_files(
            "#id_upload",
            {
                "name": "permits.csv",
                "mimeType": "text/csv",
                "buffer": (
                    "unit,plate,region,start,end\n"
                    f"Flat 002,UK-01,UK,{start.isoformat()},{end.isoformat()}"
                ).encode(),
            },
        )
        press("Preview permits")
        title("Review your permits")
        page.get_by_label("I checked the list").check()
        press("Confirm permits")
        expect(page.get_by_text("UK01", exact=True)).to_be_visible()
        for width in [320, 390, 768, 1280]:
            page.set_viewport_size({"width": width, "height": 844})
            for label in (
                "Overview",
                "Households",
                "Patrol",
                "Incidents",
                "Reports",
                "Settings",
                "Team",
                "Launch kit",
            ):
                link(label)
                no_overlap(page)
        finish_checks()
        assert not errors, errors
        print("Incident upload/review, second property, and all staff views at four widths passed.")
        browser.close()


def main():
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        addr = f"127.0.0.1:{sock.getsockname()[1]}"
        sock.close()
        code = secrets.token_urlsafe(32)
        env = {
            **os.environ,
            "DATA_DIR": tmp,
            "SETUP_CODE": code,
            "PUBLIC_URL": "",
            "RENDER_EXTERNAL_URL": "",
            "ALLOW_DEMO": "1",
            "DEBUG": "0",
        }
        args = [sys.executable, "manage.py"]
        subprocess.run(
            [*args, "migrate", "--noinput", "--verbosity=0"], cwd=ROOT, env=env, check=True
        )
        with (Path(tmp) / "test.log").open("w") as output:
            server = subprocess.Popen(
                [*args, "runserver", addr, "--noreload"],
                env=env,
                cwd=ROOT,
                stdout=output,
                stderr=output,
            )
            try:
                for _ in range(100):
                    try:
                        urllib.request.urlopen("http://" + addr + "/healthz/", timeout=1).close()
                        break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("Could not start the local test server")
                run("http://" + addr, code)
            finally:
                server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    main()
