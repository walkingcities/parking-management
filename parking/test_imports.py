from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Membership, Permit, Property
from .services import add_homes, change_access, register
from .tests import PROFILE, account, vehicle


class PermitImports(TestCase):
    headers = "Unit Number,License Plate,State,Valid From,Valid Until"
    first = "A1,EX-01,CA,2026-06-01 10:00,2026-06-01 14:00"
    second = "A2,EX02,CA,2026-06-02 10:00,2026-06-02 14:00"

    def setUp(self):
        self.clock = patch(
            "django.utils.timezone.now", return_value=datetime(2026, 6, 1, 18, tzinfo=UTC)
        )
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)
        self.site = Property.objects.create(**PROFILE)
        self.staff = account("example@example.org")
        self.membership = Membership.objects.create(site=self.site, user=self.staff, role="manager")
        add_homes(self.site, ["a1", "A2"], self.staff)
        self.client.force_login(self.staff)
        self.url = reverse("import_permits", args=[self.site.slug])

    def upload(self, *lines, header=None):
        content = "\n".join((header or self.headers, *lines))
        return self.client.post(
            self.url, {"upload": SimpleUploadedFile("test.csv", content.encode())}
        )

    def confirm(self, preview):
        return self.client.post(
            self.url, {"approved": "on", "confirm": preview.context["nonce"]}, follow=True
        )

    def test_times_duplicates_and_export_roundtrip(self):
        preview = self.upload(
            self.first, self.second, self.first, self.first.replace("2026", "2025")
        )
        self.assertContains(preview, "2 new permits")
        self.assertContains(preview, "1 duplicate")
        self.assertContains(preview, "1 ended")
        self.assertFalse(Permit.objects.exists())
        self.assertContains(self.confirm(preview), "Imported 2 permits")
        item = Permit.objects.first()
        self.assertEqual(item.plate, "EX01")
        self.assertEqual(item.start, datetime(2026, 6, 1, 17, tzinfo=UTC))
        self.assertEqual(item.source, "import")
        self.assertEqual(Permit.objects.count(), 2)
        self.assertContains(self.confirm(preview), "expired")
        data = self.client.post(reverse("export", args=[self.site.slug, "permits"])).content
        retry = self.client.post(self.url, {"upload": SimpleUploadedFile("export.csv", data)})
        self.assertContains(retry, "2 duplicate")
        self.assertNotContains(retry, "Confirm permits")
        item.ended = timezone.now()
        item.save()
        self.assertNotContains(self.upload(self.first), "Confirm permits")

    def test_errors_and_atomicity(self):
        for bad, reason in (
            (self.second.replace("A2", "A1").replace("06-02", "06-01"), "Overlapping"),
            (self.first.replace("A1", "A2"), "overlapping permits"),
            (self.second.replace("A2", "X"), "existing household"),
            (self.second.replace("EX02", "!!!"), "plate"),
            (self.second.replace("10:00", "18:00"), "after start"),
            (self.second.replace("14:00", "bad"), "YYYY"),
            (self.second.replace("06-02 14", "06-06 14"), "24 hours"),
            ("A2,,", "columns"),
        ):
            with self.subTest(row=bad):
                result = self.upload(self.first, bad)
                self.assertContains(result, reason)
                self.assertNotContains(result, "Confirm permits")
                self.assertNotIn("permit_import", self.client.session)
        self.assertContains(
            self.upload(self.first + ",pending", header=self.headers + ",status"), "authorization"
        )
        self.assertFalse(Permit.objects.exists())

    def test_unnecessary_fields_not_saved(self):
        result = self.upload(self.first + ",someone@example.org", header=self.headers + ",contact")
        self.assertNotContains(result, "someone@example.org")
        self.assertNotIn("someone@example.org", str(self.client.session.get("permit_import")))
        self.assertEqual(result.context["preview"]["saved"][0]["unit"], "a1")

    def test_booking_and_moveout_during_preview(self):
        plan = self.upload(self.first, self.second)
        current = register(self.site.homes.get(label="a1"), vehicle(), generation=1)
        self.assertContains(self.confirm(plan), "No permits were saved")
        self.assertEqual(list(Permit.objects.all()), [current])
        plan = self.upload(self.second)
        change_access(self.site, self.site.homes.get(label="A2").pk, self.staff, "move")
        self.assertContains(self.confirm(plan), "access has changed")
        self.assertEqual(list(Permit.objects.all()), [current])

    def test_dst_overlap_and_gap(self):
        self.assertContains(
            self.upload("A1,EX03,CA,2026-11-01 01:30,2026-11-01 04:30"), "clock change"
        )
        result = self.upload("A1,EX03,CA,2026-11-01T01:30-07:00,2026-11-01T01:30-08:00")
        self.assertContains(result, "1 new permit")
        self.assertContains(
            self.upload("A1,EX03,CA,2027-03-14 02:30,2027-03-14 04:30"), "clock change"
        )

    def test_expiry_and_roles(self):
        plan = self.upload(self.first)
        self.now.return_value += timedelta(minutes=16)
        self.assertContains(self.confirm(plan), "preview expired")
        for role in ["board", "patrol"]:
            self.membership.role = role
            self.membership.save()
            self.assertEqual(self.upload(self.first).status_code, 403)
            self.assertEqual(
                self.client.get(reverse("sample_permits", args=[self.site.slug])).status_code, 403
            )
        self.assertFalse(Permit.objects.exists())

    def test_one_property_cannot_confirm_another_preview(self):
        other = Property.objects.create(**PROFILE)
        Membership.objects.create(user=self.staff, site=other, role="manager")
        add_homes(other, ["A1"], self.staff)
        plan = self.upload(self.first)
        self.url = reverse("import_permits", args=[other.slug])
        self.assertContains(self.confirm(plan), "preview expired")
        self.assertFalse(Permit.objects.exists())
