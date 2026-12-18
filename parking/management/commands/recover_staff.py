"""Last-resort, operator-only reset in the installation's private terminal."""

from getpass import getpass

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from parking.models import StaffProfile
from parking.services import log


class Command(BaseCommand):
    help = (
        "After verifying identity, replace a lost authenticator and password for a staff account."
    )

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, email, **options):
        user = (
            User.objects.filter(
                username=email.lower(),
                is_active=True,
                parking__demo_until=None,
            )
            .select_related("parking")
            .first()
        )
        if not user or not hasattr(user, "parking") or not user.parking.totp_secret:
            raise CommandError("No matching staff account with two-step sign-in enabled.")
        self.stdout.write(
            "Verify identity independently. Continuing will sign out every device and remove two-step sign-in."
        )
        if input("Type the full verified email to continue: ").strip().lower() != user.username:
            raise CommandError("Email did not match. No change made.")
        password = getpass("New password: ")
        if (
            password != getpass("Repeat new password: ")
            or len(password) > 256
            or user.check_password(password)
        ):
            raise CommandError("Use a different matching password of up to 256 characters.")
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        original = user.password
        user.set_password(password)
        with transaction.atomic():
            if not StaffProfile.objects.filter(
                user=user, totp_secret=user.parking.totp_secret
            ).update(totp_secret="", last_otp_step=-1) or not User.objects.filter(
                pk=user.pk, password=original, is_active=True
            ).update(password=user.password):
                raise CommandError("Account changed. Please verify it again.")
            for membership in user.memberships.select_related("site"):
                log(
                    membership.site,
                    "Installation operator",
                    "Staff sign-in recovered",
                    user.username,
                )
        self.stdout.write(
            "Password replaced. Sign in privately and enable two-step sign-in again now."
        )
