from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from parking.models import GuestLink, Property, StaffInvite, Throttle


class Command(BaseCommand):
    help = "Clear expired demos, invitations, sessions and rate limits."

    @transaction.atomic
    def handle(self, **options):
        now = timezone.now()
        Session.objects.filter(expire_date__lt=now).delete()
        Property.objects.filter(demo_until__lte=now).delete()
        User.objects.filter(parking__demo_until__lte=now).delete()
        GuestLink.objects.filter(expires__lt=now).delete()
        StaffInvite.objects.filter(expires__lt=now).delete()
        Throttle.objects.filter(since__lt=now - timedelta(days=1)).delete()
