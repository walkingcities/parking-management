from io import StringIO
from unittest.mock import patch

import pyotp
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from .models import Membership, Property, Throttle
from .services import add_homes
from .tests import PASSWORD, PROFILE, account


class Recovery(TestCase):
    def setUp(self):
        self.user = account("manager@example.org")
        self.site = Property.objects.create(**PROFILE)
        Membership.objects.create(site=self.site, user=self.user, role="manager")
        self.user.parking.totp_secret = pyotp.random_base32()
        self.user.parking.save()
        self.client.force_login(self.user)

    def reset(self, email, password):
        with (
            patch("builtins.input", return_value=email),
            patch("parking.management.commands.recover_staff.getpass", return_value=password),
        ):
            call_command("recover_staff", self.user.email, stdout=StringIO())

    def test_recovery_invalidates_sessions_and_records_audit(self):
        with self.assertRaises(CommandError):
            self.reset("wrong@example.org", "wrong")
        with self.assertRaises(CommandError):
            self.reset(self.user.email, PASSWORD)
        self.user.refresh_from_db()
        self.assertTrue(self.user.parking.totp_secret)
        self.assertTrue(self.user.check_password(PASSWORD))
        self.reset(self.user.email, "Synthetic-reset-only!621")
        self.user.refresh_from_db()
        self.assertFalse(self.user.parking.totp_secret)
        self.assertFalse(self.user.check_password(PASSWORD))
        self.assertEqual(self.client.get(reverse("security")).status_code, 302)
        self.assertEqual(self.site.events.first().action, "Staff sign-in recovered")
        self.assertEqual(
            self.client.post(
                reverse("login"), {"email": self.user.email, "password": "Synthetic-reset-only!621"}
            ).status_code,
            302,
        )

    def test_shared_network_counts_only_incorrect_household_codes(self):
        self.client.logout()
        label, code = add_homes(self.site, ["Unit X"], "Manager")[0]
        url = reverse("resident", args=[self.site.slug])
        for _ in range(45):
            self.assertEqual(self.client.post(url, {"code": code}).status_code, 302)
        self.assertEqual(Throttle.objects.get().attempts, 0)
        for _ in range(40):
            self.client.post(url, {"code": "invalid"})
        self.assertContains(self.client.post(url, {"code": code}), "wait five minutes")
