import csv
import io
import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from .models import Check, Incident, Membership, Property
from .services import shift_report, shift_start
from .tests import PROFILE, account


class Coverage(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.site = Property.objects.create(**PROFILE, patrol_days=list(range(7)))
        cls.site.created = datetime(2026, 1, 1, tzinfo=UTC)
        cls.site.save(update_fields=["created"])
        cls.manager = account("manager@example.org")
        cls.board = account("board@example.org")
        cls.patrol = account("patrol@example.org")
        for user, role in [(cls.manager, "manager"), (cls.patrol, "patrol"), (cls.board, "board")]:
            Membership.objects.create(user=user, site=cls.site, role=role)
        cls.entry = cls.site.zones.create(name="West")
        cls.gate = cls.site.zones.create(name="Gate")

    def url(self, name, *args):
        return reverse(name, args=[self.site.slug, *args])

    def setUp(self):
        clock = patch(
            "django.utils.timezone.now", return_value=datetime(2026, 4, 8, 12, tzinfo=UTC)
        )
        clock.start()
        self.addCleanup(clock.stop)
        self.client.force_login(self.manager)

    def log(self, time, zone=None, empty=False):
        return Check.objects.create(
            zone=zone or self.entry,
            agent=self.patrol,
            observed=time,
            plate="" if empty else "EXAMPLEONLY",
            region="" if empty else "WA",
            status="empty" if empty else "missing",
        )

    def test_shift_keeps_only_its_own_checks_and_reviews(self):
        since = shift_start(self.site, date(2026, 4, 5))
        self.log(since - timedelta(seconds=1))
        self.log(since)
        case = self.log(since + timedelta(hours=9))
        Incident.objects.create(
            observation=case,
            reason="permit",
            notes="Test only",
            due_review=True,
            reviewed_at=since + timedelta(hours=12),
            delivered=True,
        )
        self.log(since + timedelta(hours=14), self.gate, empty=True)
        self.log(since + timedelta(days=1))
        report = self.client.get(self.url("reports"), {"end": "2026-04-05"})
        data = report.context["shifts"][0]
        self.assertEqual(
            (data["total"], data["distinct"], data["repeats"], data["empty"]), (2, 1, 1, 1)
        )
        self.assertEqual((data["incidents"], data["escalations"], data["reviewed"]), (1, 1, 1))
        self.assertEqual(
            (report.context["expected"], report.context["partial"], report.context["unknown"]),
            (7, 1, 5),
        )
        self.assertFalse(data["ongoing"])
        self.assertEqual(set(data["visited"]), {"Gate", "West"})
        self.assertEqual(
            self.client.get(self.url("reports"), {"end": "2026-04-08"}).status_code, 404
        )
        self.assertEqual(self.client.get(self.url("reports")).context["expected"], 6)

    def test_private_notes_and_aggregate_export(self):
        self.log(datetime(2026, 4, 6, 4, tzinfo=UTC))
        page = self.url("shift_review", "2026-04-05")
        request = {
            "outcome": "follow_up",
            "request_id": uuid.uuid4(),
            "note": "Confidential test note",
        }
        self.client.post(page, request)
        self.client.post(page, request)
        self.assertEqual(self.site.shift_reviews.count(), 1)
        self.client.post(page, {**request, "request_id": uuid.uuid4(), "outcome": "excused"})
        self.assertEqual(Check.objects.count(), 1)
        self.assertEqual(self.site.shift_reviews.count(), 2)
        self.assertContains(self.client.get(page), "Confidential test note")
        self.client.force_login(self.board)
        summary = self.client.get(self.url("reports"))
        self.assertContains(summary, "Approved exception")
        self.assertEqual(self.client.post(page, request).status_code, 403)
        self.assertEqual(self.client.post(self.url("export", "reviews")).status_code, 403)
        response = self.client.get(self.url("coverage_csv"), {"days": "28"})
        rows = list(csv.DictReader(io.StringIO(response.content.decode())))
        self.assertEqual(len(rows), 28)
        self.assertEqual(rows[2]["review_status"], "Approved exception")
        self.assertEqual(rows[2]["areas_without_entry"], "Gate")
        for private in [
            "Confidential test note",
            "manager@example.org",
            "EXAMPLEONLY",
            "patrol@example.org",
        ]:
            self.assertNotContains(summary, private)
            self.assertNotContains(response, private)
        self.client.force_login(self.patrol)
        self.assertEqual(self.client.get(self.url("coverage_csv")).status_code, 403)

    def test_no_assumed_missed_days_before_setup(self):
        self.site.created = datetime(2026, 4, 7, 10, tzinfo=UTC)
        self.site.save(update_fields=["created"])
        report = self.client.get(self.url("reports"))
        self.assertEqual(report.context["expected"], 0)
        self.assertContains(report, "Before setup")

    def test_dst_shift_duration_uses_local_calendar_days(self):
        for day, expected in [(date(2026, 3, 7), 23), (date(2026, 10, 31), 25)]:
            shift = shift_report(self.site, 1, day)[0]
            self.assertEqual(
                shift["end"].astimezone(UTC) - shift["start"].astimezone(UTC),
                timedelta(hours=expected),
            )
            self.assertEqual(shift["start"].hour, 18)
