"""End-to-end application tests using only fictional identifiers and isolated test data."""

import hashlib
import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from zipfile import ZipFile

import pyotp
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import PermitForm, ProfileForm, RosterForm
from .models import (
    Check,
    GuestLink,
    Household,
    Membership,
    Permit,
    Property,
    StaffProfile,
)
from .services import (
    active,
    add_homes,
    cases,
    change_access,
    digest,
    history_cutoff,
    home_hash,
    lookup,
    next_opening,
    peak,
    record,
    register,
    sanitize_image,
    save_zones,
    shift_report,
)

PASSWORD = "Synthetic-test-only!PL4"
PROFILE = {
    "name": "Meadow Commons",
    "contact": "office@example.org",
    "region": "CA",
    "kind": "hoa",
    "tz": "America/Los_Angeles",
}
POLICY = {
    "areas": "Courtyard\nVisitor row, 24",
    "rules": "Keep exits clear",
    "capacity": 1,
    "max_hours": 720,
    "guest_hours": 24,
    "shift_hour": 18,
    "months": 12,
    "threshold": 3,
}


def vehicle(plate="CAR101", **extra):
    return {
        "plate": plate,
        "region": "CA",
        "hours": 4,
        "request_id": uuid.uuid4(),
        "confirm": "on",
        **extra,
    }


def account(name):
    user = User.objects.create_user(username=name, email=name, password=PASSWORD, first_name="Sam")
    StaffProfile.objects.create(user=user)
    return user


@override_settings(SETUP_CODE="synthetic-setup-only")
class FirstRun(TestCase):
    def claim(self):
        return self.client.post(
            reverse("claim"),
            {
                "name": "Taylor",
                "email": "manager@example.org",
                "password": PASSWORD,
                "setup": "synthetic-setup-only",
            },
        )

    def test_practice_settings_prefill_without_bypassing_review(self):
        self.claim()
        url = reverse("demo_settings")
        plan = dict(
            format="walkingcities-1",
            kind="other",
            homes=5,
            capacity=3,
            hours=72,
            zones=["Visitor lot", "North row"],
        )

        def send(body):
            return self.client.post(
                url, {"settings": SimpleUploadedFile("parking-settings.json", body)}, follow=True
            )

        self.assertContains(send(json.dumps(plan).encode()), "Demo settings loaded")
        draft = self.client.session["draft"]
        self.assertRedirects(self.client.get("/setup/2/"), "/setup/1/")
        for invalid in [b"[]", b"{", b"[" * 4100, b"null", b"\xff"] + [
            json.dumps({**plan, **bad}).encode()
            for bad in [
                {"homes": 2501},
                {"capacity": True},
                {"hours": 0},
                {"kind": []},
                {"zones": [{}]},
                {"zones": ["North row"] * 2},
                {"zones": ["Secret"]},
                {"format": "invalid"},
                {"roster": []},
            ]
        ]:
            self.assertContains(send(invalid), "Couldn’t read")
            self.assertEqual(self.client.session["draft"], draft)
        self.client.post("/setup/1/", {**PROFILE, "kind": "other"})
        initial = self.client.get("/setup/2/").context["form"].initial
        self.assertEqual(initial["areas"], "Visitor lot\nNorth row")
        self.assertEqual(
            (initial["capacity"], initial["guest_hours"], initial["max_hours"]), (3, 72, 72)
        )
        page = self.client.post("/setup/2/", {**POLICY, **initial}, follow=True)
        self.assertContains(page, "Home 105")
        self.assertNotContains(page, "Home 106")
        self.assertRedirects(self.client.get("/setup/4/"), "/setup/3/")
        self.assertFalse(Property.objects.exists())
        self.client.force_login(account("worker@example.org"))
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_setup_wizard_import_and_kit(self):
        self.assertContains(self.client.get("/"), "Set up a property")
        self.assertRedirects(self.claim(), "/setup/1/")
        self.assertEqual(self.client.get("/setup/4/").url, "/setup/1/")
        self.assertRedirects(self.client.post("/setup/1/", PROFILE), "/setup/2/")
        self.assertRedirects(self.client.post("/setup/2/", POLICY), "/setup/3/")
        csv = SimpleUploadedFile(
            "units.csv", b"Unit,Owner\nA,ignored\nB,private@example.org\na,ignored"
        )
        self.assertRedirects(self.client.post("/setup/3/", {"upload": csv}), "/setup/4/")
        preview = self.client.get("/setup/4/")
        self.assertContains(preview, "Duplicate rows skipped")
        self.assertNotContains(preview, "private@example.org")
        self.assertFalse(Property.objects.exists())
        nonce = preview.context["roster"]["nonce"]
        kit = self.client.post("/setup/4/", {"nonce": nonce}, follow=True)
        self.assertContains(kit, "Print private cards")
        self.assertContains(kit, "data:image/png;base64,")
        self.assertEqual(Household.objects.count(), 2)
        site = Property.objects.get()
        self.assertEqual(site.zones.get(name="Visitor row").hours, 24)
        self.assertEqual(site.homes.get(label="A").digest, home_hash(kit.context["cards"][0][1]))
        self.client.post("/setup/4/", {"nonce": nonce})
        self.assertEqual(Property.objects.count(), 1)
        self.assertTrue(self.client.get(reverse("settings", args=[site.slug])).status_code == 200)
        self.client.post(reverse("forget", args=[site.slug]))
        self.assertNotContains(
            self.client.get(reverse("kit", args=[site.slug])), "Preview private cards"
        )

    def test_second_claim_blocked_and_csrf(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post("/start/", {}).status_code, 403)
        self.assertEqual(self.client.post("/start/", {"setup": "bad"}).status_code, 200)
        self.assertEqual(User.objects.count(), 0)
        self.claim()
        self.assertRedirects(Client().get("/start/"), reverse("login"))
        self.assertEqual(User.objects.count(), 1)

    @patch("django.utils.timezone.now")
    def test_two_step_and_replay(self, clock):
        clock.return_value = datetime(2026, 4, 1, 10, 0, 29, 999999, tzinfo=UTC)
        self.claim()
        key = self.client.get(reverse("security")).context["key"]
        otp = pyotp.TOTP(key)
        other = Client()
        other.force_login(User.objects.get())
        setup_code = otp.at(clock.return_value)
        self.client.post(reverse("security"), {"otp": setup_code, "password": PASSWORD})
        self.assertEqual(other.get(reverse("security")).status_code, 302)
        self.assertEqual(self.client.get(reverse("security")).status_code, 200)
        self.client.logout()
        data = {"password": PASSWORD, "email": "manager@example.org"}
        self.assertContains(self.client.post(reverse("login"), data), "Check your email")
        data["otp"] = setup_code
        self.assertEqual(self.client.post(reverse("login"), data).status_code, 200)
        clock.return_value += timedelta(microseconds=1)
        data["otp"] = otp.at(clock.return_value)
        self.assertEqual(self.client.post(reverse("login"), data).status_code, 302)
        self.client.logout()
        self.assertEqual(self.client.post(reverse("login"), data).status_code, 200)

    @override_settings(ALLOW_DEMO=True)
    def test_demo_isolation_expiry_and_cleanup(self):
        landing = self.client.post(reverse("demo"), follow=True)
        self.assertContains(landing, "Willow Court")
        demo = Property.objects.get()
        for route in [
            "dashboard",
            "resident",
            "patrol",
            "reports",
            "team",
            "homes",
            "kit",
            "settings",
            "incidents",
        ]:
            self.assertEqual(self.client.get(reverse(route, args=[demo.slug])).status_code, 200)
        guest = Client()
        self.assertEqual(guest.get(reverse("resident", args=[demo.slug])).status_code, 404)
        cards = self.client.get(reverse("kit", args=[demo.slug])).context["cards"]
        self.client.post(reverse("resident", args=[demo.slug]), {"code": cards[0][1]})
        result = self.client.post(
            reverse("invite_guest", args=[demo.slug]), {"hours": 4}, follow=True
        )
        link = result.context["link"].split("testserver")[-1]
        self.assertContains(guest.post(link, vehicle(), follow=True), "Permit confirmed")
        self.assertEqual(guest.get(link).status_code, 410)
        self.assertEqual(guest.get(reverse("resident", args=[demo.slug])).status_code, 404)
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(hours=3)):
            call_command("tidy")
        self.assertEqual(Property.objects.count(), 0)
        self.assertEqual(User.objects.count(), 0)

    def test_map_requires_a_public_secure_url(self):
        for value in ("http://example.org/map", "https://user@example.org/map", "file:///private"):
            self.assertFalse(ProfileForm({**PROFILE, "map_url": value}).is_valid())
        self.assertTrue(ProfileForm({**PROFILE, "map_url": "https://example.org/map"}).is_valid())

    def test_bad_imports(self):
        for s in (
            b"unit\n",
            b"unit,name\n,Sam",
            b"wrong,other\nx,y",
            b"unit\n\xff",
            b'unit\n"broken',
        ):
            self.assertFalse(
                RosterForm({}, {"upload": SimpleUploadedFile("list.csv", s)}).is_valid()
            )
        form = RosterForm(
            {"column": "Door"},
            {"upload": SimpleUploadedFile("list.csv", b"Door,Ignore\nA1,x\nA1,y\nA2,z")},
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["units"], ["A1", "A2"])


class ParkingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = account("manager@example.org")
        cls.agent = account("patrol@example.org")
        cls.viewer = account("board@example.org")
        cls.site = Property.objects.create(
            **PROFILE, **{k: v for k, v in POLICY.items() if k != "areas"}
        )
        cls.other = Property.objects.create(
            name="Forest Place", tz="Europe/Paris", capacity=2, contact="desk@example.org"
        )
        save_zones(cls.site, [("Central", None), ("West", 12)])
        cls.zone = cls.site.zones.first()
        for user, role in [(cls.manager, "manager"), (cls.agent, "patrol"), (cls.viewer, "board")]:
            Membership.objects.create(site=cls.site, user=user, role=role)
        cls.cards = add_homes(cls.site, ["A1-private-household", "A2"], "Test")
        cls.home = cls.site.homes.first()
        add_homes(cls.other, ["A1"], "Test")

    def url(self, name, *args):
        return reverse(name, args=[self.site.slug, *args])

    def issue(self, plate="CAR101", **kw):
        return register(self.home, vehicle(plate, **kw), generation=1)

    def resident(self):
        self.client.post(self.url("resident"), {"code": self.cards[0][1]})

    def observed(self, plate="CAR101", mode="incident", **kw):
        return record(
            self.site,
            self.agent,
            {
                "plate": plate,
                "region": "CA",
                "zone": self.zone,
                "reason": "permit",
                "notes": "No registration at check",
                "image": b"",
                "slip": "X-21",
                "delivered": True,
                "request_id": uuid.uuid4(),
                **kw,
            },
            mode,
        )

    def test_private_access(self):
        self.assertNotContains(self.client.get(self.url("resident")), self.home.label)
        self.assertRedirects(self.client.get(self.url("book")), self.url("resident"))
        self.resident()
        self.assertContains(self.client.get(self.url("resident")), "Your parking")
        self.assertNotContains(
            self.client.get(reverse("resident", args=[self.other.slug])), "Your parking"
        )
        self.client.post(self.url("book"), vehicle("ca-123"))
        self.assertEqual(Permit.objects.get().plate, "CA123")
        self.assertEqual(
            self.client.post(self.url("end", Permit.objects.get().pk)).status_code, 302
        )
        self.assertFalse(active(self.site).exists())

    def test_private_calendar_excludes_credentials_and_vehicle_details(self):
        self.resident()
        permit = self.issue("EXACT22")
        route = self.url("reminder", permit.pk)
        self.assertEqual(Client().get(route).status_code, 404)
        response = self.client.get(route)
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/calendar", response["Content-Type"])
        lines = response.content.decode().split("\r\n")
        self.assertIn("DTSTART:" + permit.end.strftime("%Y%m%dT%H%M%SZ"), lines)
        self.assertIn("TRIGGER:-PT15M", lines)
        for secret in (
            permit.plate,
            self.home.label,
            self.cards[0][1],
            self.site.name,
            str(permit.request_id),
        ):
            self.assertNotIn(secret.encode(), response.content)
        self.client.post(self.url("end", permit.pk))
        self.assertEqual(self.client.get(route).status_code, 404)

    def test_idempotent_replay_and_switch_rollback(self):
        data = vehicle()
        first = register(self.home, data, generation=1)
        self.assertEqual(register(self.home, data, generation=1).pk, first.pk)
        self.assertEqual(Permit.objects.count(), 1)
        self.issue("LATER", start=timezone.now() + timedelta(hours=6))
        with self.assertRaises(ValidationError):
            register(self.home, vehicle("NEXT", hours=10), generation=1, replace=first)
        self.assertEqual(active(self.site).get().plate, "CAR101")
        register(self.home, vehicle("NEXT"), generation=1, replace=first)
        self.assertEqual(active(self.site).get().plate, "NEXT")

    def test_boundaries_and_capacity(self):
        self.assertEqual(peak([(1, 2), (2, 3), (1, 4)]), 2)
        first = self.issue()
        self.issue("NEXT", start=first.end)
        with self.assertRaises(ValidationError):
            self.issue("BUSY")
        another = self.other.homes.first()
        for p in ("CAR101", "EXTRA"):
            register(another, vehicle(p), generation=1)
        self.assertEqual(active(self.other).count(), 2)
        self.assertEqual(lookup(self.site, "EXTRA", "CA")["status"], "missing")

    def test_dst_and_calendar_window(self):
        with timezone.override(self.site.zoneinfo):
            form = PermitForm({**vehicle(), "start": "2026-11-01T01:30"}, maximum=24)
            self.assertFalse(form.is_valid())
            self.assertIn("start", form.errors)
            dt = datetime(2024, 2, 29, 16, tzinfo=UTC)
            self.assertEqual(history_cutoff(self.site, dt), datetime(2023, 2, 28, 16, tzinfo=UTC))

    def test_suggest_exact_boundary_or_skip_a_short_gap(self):
        self.resident()
        first = self.issue()
        later = self.issue("TWO", start=first.end + timedelta(hours=3))
        self.assertEqual(next_opening(self.site, self.home, 3), first.end)
        self.assertEqual(next_opening(self.site, self.home, 4), later.end)
        page = self.client.get(self.url("book"))
        self.assertContains(page, "Start at the next opening")
        offered = page.context["opening"]
        self.assertEqual(offered, later.end)
        self.client.post(self.url("book"), vehicle("THREE", opening=offered.isoformat()))
        self.assertEqual(Permit.objects.get(plate="THREE").start, offered)
        self.assertEqual(active(self.site).get(), first)

    def test_opening_rechecked_when_another_device_books(self):
        self.resident()
        first = self.issue()
        offer = self.client.get(self.url("book")).context["opening"]
        self.issue("TAKEN", start=first.end)
        response = self.client.post(self.url("book"), vehicle("THREE", opening=offer.isoformat()))
        self.assertContains(response, "Availability changed")
        self.assertFalse(Permit.objects.filter(plate="THREE").exists())

    def test_unused_capacity_and_replay_after_cancellation(self):
        self.site.capacity = 2
        self.site.save()
        data = vehicle()
        first = register(self.home, data, generation=1)
        self.assertIsNone(next_opening(self.site, self.home, 1))
        first.ended = timezone.now()
        first.save()
        with self.assertRaises(ValidationError):
            register(self.home, data, generation=1)

    def test_link_and_stay_lengths_are_independent(self):
        self.resident()
        result = self.client.post(
            self.url("invite_guest"), {"lifespan": 168, "hours": 4}, follow=True
        )
        self.assertContains(result, "Register by")
        invite = GuestLink.objects.get()
        self.assertGreater(invite.expires, timezone.now() + timedelta(hours=167))
        self.assertEqual(invite.hours, 4)
        self.client.post(self.url("invite_guest"), {"lifespan": 999, "hours": 4})
        self.assertEqual(GuestLink.objects.count(), 1)

    def test_household_rotation_removes_sessions(self):
        self.resident()
        self.issue()
        self.client.post(self.url("invite_guest"), {"hours": 4})
        change_access(self.site, self.home.pk, self.manager, "rotate")
        self.assertTrue(GuestLink.objects.get().used)
        self.assertNotContains(self.client.get(self.url("resident")), "Your parking")
        self.assertTrue(active(self.site).exists())
        change_access(self.site, self.home.pk, self.manager, "move")
        self.assertFalse(active(self.site).exists())

    def test_suspension(self):
        self.resident()
        change_access(self.site, self.home.pk, self.manager, "suspend")
        self.assertNotContains(self.client.get(self.url("resident")), "Your parking")
        with self.assertRaises(ValidationError):
            self.issue()

    def test_guest_link_expiry_and_one_use(self):
        self.resident()
        result = self.client.post(self.url("invite_guest"), {"hours": 4}, follow=True)
        link = result.context["link"].split("testserver")[-1]
        visitor = Client()
        self.assertNotContains(visitor.get(link), "A1-private-household")
        self.assertEqual(visitor.post(link, vehicle(hours=6)).status_code, 200)
        self.assertFalse(Permit.objects.exists())
        self.assertContains(visitor.post(link, vehicle(), follow=True), "Permit confirmed")
        self.assertEqual(
            visitor.get(self.url("reminder", Permit.objects.get().pk)).status_code, 200
        )
        self.assertEqual(visitor.get(link).status_code, 410)
        self.home.invites.create(
            digest=digest("guest", "past"),
            generation=1,
            expires=timezone.now() - timedelta(seconds=1),
            hours=1,
        )
        self.assertEqual(visitor.get(self.url("redeem", "past")).status_code, 410)

    def test_lookup_log_and_replay(self):
        self.client.force_login(self.agent)
        self.issue()
        url = self.url("patrol")
        result = self.client.post(url, {"mode": "lookup", "plate": "car-101", "region": "ca"})
        self.assertContains(result, "Valid permit")
        self.assertNotContains(result, "A1-private-household")
        self.assertFalse(Check.objects.exists())
        data = {
            "mode": "log",
            "ticket": result.context["ticket"],
            "zone": self.zone.pk,
            "request_id": uuid.uuid4(),
        }
        self.client.post(url, data)
        self.client.post(url, data)
        self.assertEqual(Check.objects.count(), 1)
        self.assertEqual(Check.objects.get().status, "valid")
        self.client.post(url, {**data, "request_id": uuid.uuid4()})
        self.assertEqual(Check.objects.count(), 1)
        self.client.post(url, {**data, "ticket": "invalid", "request_id": uuid.uuid4()})
        with patch("time.time", return_value=timezone.now().timestamp() + 310):
            self.client.post(url, {**data, "request_id": uuid.uuid4()})
        self.assertEqual(Check.objects.count(), 1)

    def test_recheck_before_incident_and_duplicate(self):
        self.issue()
        with self.assertRaises(ValidationError):
            self.observed()
        self.observed("OTHER")
        with self.assertRaises(ValidationError):
            self.observed("OTHER")
        self.assertEqual(Check.objects.count(), 1)

    def test_escalate_and_correct(self):
        at = timezone.now()
        rows = []
        for days in [6, 4, 0]:
            with patch("django.utils.timezone.now", return_value=at - timedelta(days=days)):
                rows.append(self.observed())
        self.assertEqual([x.due_review for x in rows], [False, False, True])
        self.client.force_login(self.manager)
        self.client.post(
            self.url("case", rows[1].pk), {"decision": "Wrong vehicle", "action": "void"}
        )
        self.assertEqual(lookup(self.site, "CAR101", "CA")["count"], 2)
        self.assertEqual(cases(self.site).count(), 3)

    def test_photos_and_permissions(self):
        stream = io.BytesIO()
        photo = Image.new("RGB", (100, 100))
        photo.save(stream, "JPEG", exif=b"Exif\0\0sensitive")
        clean = sanitize_image(SimpleUploadedFile("example.jpg", stream.getvalue()))
        self.assertNotIn(b"sensitive", clean)
        with self.assertRaises(ValidationError):
            sanitize_image(SimpleUploadedFile("fake.jpg", b"no image"))
        report = self.observed(image=clean)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(self.url("evidence", report.pk)).content, clean)
        for user in (self.agent, self.viewer):
            self.client.force_login(user)
            for name, args in [
                ("homes", []),
                ("team", []),
                ("case", [report.pk]),
                ("evidence", [report.pk]),
                ("export", ["homes"]),
            ]:
                self.assertEqual(self.client.get(self.url(name, *args)).status_code, 403)
        self.assertEqual(self.client.get(self.url("patrol")).status_code, 403)
        report = self.client.get(self.url("reports"))
        self.assertNotContains(report, "CAR101")
        self.assertNotContains(report, "No registration at check")

    def test_revocation_and_separate_sites(self):
        self.client.force_login(self.agent)
        self.assertEqual(
            self.client.get(reverse("patrol", args=[self.other.slug])).status_code, 404
        )
        self.assertEqual(self.client.get(self.url("patrol")).status_code, 200)
        Membership.objects.filter(user=self.agent).delete()
        self.assertEqual(self.client.get(self.url("patrol")).status_code, 404)

    def test_team_invite_and_offboarding(self):
        self.client.force_login(self.manager)
        response = self.client.post(
            self.url("team"), {"email": "night@example.org", "role": "patrol"}, follow=True
        )
        link = response.context["link"].split("testserver")[-1]
        staff = Client()
        self.assertEqual(
            staff.post(link, {"name": "Night Agent", "password": PASSWORD}).status_code, 302
        )
        self.assertEqual(Client().get(link).status_code, 410)
        self.assertEqual(staff.get(self.url("patrol")).status_code, 200)
        member = Membership.objects.get(user__email="night@example.org")
        self.client.post(self.url("remove", "member", member.pk))
        self.assertEqual(staff.get(self.url("patrol")).status_code, 404)

    def test_manager_exports_and_roster_retry(self):
        self.client.force_login(self.manager)
        self.issue()
        self.observed("OTHER")
        for kind in ["homes", "checks", "permits", "incidents", "audit"]:
            response = self.client.post(self.url("export", kind))
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(self.home.digest.encode(), response.content)
            self.assertGreater(len(response.content.splitlines()), 1)
        response = self.client.post(
            self.url("roster"), {"labels": "A1-private-household\n=2+2"}, follow=True
        )
        nonce = response.context["roster"]["nonce"]
        for _ in range(2):
            self.client.post(self.url("roster"), {"save": nonce})
        self.assertEqual(self.site.homes.count(), 3)
        self.assertIn(b"'=2+2", self.client.post(self.url("export", "homes")).content)

    def test_manager_handoff_and_verified_optional_photos(self):
        self.client.force_login(self.manager)
        self.issue()
        image = b"illustrative-test-photo"
        event = self.observed("OTHER", image=image)
        add_homes(self.other, ["Other court only"], "Another manager")
        url = self.url("handoff")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {}).status_code, 302)
        for include in [False, True]:
            response = self.client.post(url, {"confirm": "on", "photos": "on" if include else ""})
            self.assertEqual(response["Content-Type"], "application/zip")
            with ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
                self.assertIsNone(archive.testzip())
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(manifest["files"]["homes.csv"]["records"], 2)
                self.assertEqual(manifest["property"]["name"], self.site.name)
                for name, meta in manifest["files"].items():
                    data = archive.read(name)
                    self.assertEqual(hashlib.sha256(data).hexdigest(), meta["sha256"])
                content = b"\n".join(archive.read(n) for n in archive.namelist())
                for secret in [
                    self.home.digest,
                    self.cards[0][1],
                    self.manager.password,
                    "Other court only",
                ]:
                    self.assertNotIn(secret.encode(), content)
                self.assertIn(self.home.label.encode(), content)
                self.assertEqual(image in content, include)
        event.image = b"corrupted-test-image"
        event.save(update_fields=["image"])
        result = self.client.post(url, {"confirm": "on", "photos": "on"}, follow=True)
        self.assertContains(result, "photo could not be verified")
        self.assertFalse(result.streaming)

    def test_only_assigned_manager_can_create_property_archive(self):
        for user, code in [
            (self.viewer, 403),
            (self.agent, 403),
            (account("stranger@example.org"), 404),
        ]:
            self.client.force_login(user)
            self.assertEqual(
                self.client.post(self.url("handoff"), {"confirm": "on"}).status_code, code
            )

    def test_overnight_coverage(self):
        local = datetime(2026, 4, 7, 5, tzinfo=self.site.zoneinfo)
        with patch("django.utils.timezone.now", return_value=local.astimezone(UTC)):
            self.observed(mode="empty")
            self.observed(mode="log")
            self.observed(mode="log")
            row = shift_report(self.site)[0]
            self.assertEqual(row["start"].day, 6)
            self.assertEqual([row["total"], row["distinct"], row["empty"]], [2, 1, 1])
