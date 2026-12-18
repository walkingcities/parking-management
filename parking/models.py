import secrets
import uuid
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from django.utils import timezone


def random_key():
    return secrets.token_hex(6)


class Property(models.Model):
    slug = models.SlugField(unique=True, default=random_key)
    name = models.CharField(max_length=70)
    kind = models.CharField(max_length=24, default="hoa")
    tz = models.CharField(max_length=70)
    contact = models.CharField(max_length=140)
    map_url = models.URLField(blank=True, max_length=500)
    rules = models.TextField(blank=True)
    region = models.CharField(max_length=12, blank=True)
    capacity = models.PositiveSmallIntegerField(default=1)
    max_hours = models.PositiveIntegerField(default=24)
    guest_hours = models.PositiveIntegerField(default=12)
    threshold = models.PositiveSmallIntegerField(default=3)
    months = models.PositiveSmallIntegerField(default=12)
    shift_hour = models.PositiveSmallIntegerField(default=18)
    patrol_days = models.JSONField(default=list, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    demo_until = models.DateTimeField(null=True, blank=True)

    @property
    def zoneinfo(self):
        return ZoneInfo(self.tz)

    def __str__(self):
        return self.name


class Zone(models.Model):
    site = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="zones")
    name = models.CharField(max_length=60)
    hours = models.PositiveIntegerField(null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["site", "name"], name="zone_names")]

    def __str__(self):
        return self.name


class StaffProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="parking"
    )
    totp_secret = models.CharField(max_length=64, blank=True)
    last_otp_step = models.BigIntegerField(default=-1)
    demo_until = models.DateTimeField(null=True, blank=True)


class Membership(models.Model):
    ROLES = [("manager", "Manager"), ("patrol", "Patrol agent"), ("board", "Board viewer")]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    site = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(choices=ROLES, max_length=12)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["site", "user"], name="site_members")]


class StaffInvite(models.Model):
    site = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="staff_invites")
    email = models.EmailField()
    role = models.CharField(choices=Membership.ROLES, max_length=12)
    digest = models.CharField(max_length=64, unique=True)
    expires = models.DateTimeField()
    used = models.BooleanField(default=False)


class Household(models.Model):
    site = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="homes")
    label = models.CharField(max_length=80)
    digest = models.CharField(max_length=64, unique=True)
    generation = models.PositiveIntegerField(default=1)
    suspended = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["label"]
        constraints = [models.UniqueConstraint(fields=["site", "label"], name="home_labels")]

    def __str__(self):
        return self.label


class GuestLink(models.Model):
    home = models.ForeignKey(Household, on_delete=models.CASCADE, related_name="invites")
    generation = models.PositiveIntegerField()
    digest = models.CharField(max_length=64, unique=True)
    expires = models.DateTimeField()
    used = models.BooleanField(default=False)
    hours = models.PositiveIntegerField()


class Permit(models.Model):
    home = models.ForeignKey(Household, on_delete=models.CASCADE, related_name="permits")
    plate = models.CharField(max_length=18)
    region = models.CharField(max_length=12, blank=True)
    start = models.DateTimeField()
    end = models.DateTimeField()
    issued = models.DateTimeField(default=timezone.now)
    ended = models.DateTimeField(null=True, blank=True)
    request_id = models.UUIDField(default=uuid.uuid4, unique=True)
    source = models.CharField(max_length=24, default="resident")

    class Meta:
        ordering = ["start"]
        indexes = [models.Index(fields=["plate", "region", "start", "end"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start__lt=models.F("end")), name="permit_duration"
            )
        ]


class Check(models.Model):
    zone = models.ForeignKey(Zone, on_delete=models.CASCADE, related_name="checks")
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.RESTRICT)
    observed = models.DateTimeField(default=timezone.now, db_index=True)
    plate = models.CharField(max_length=18, blank=True, db_index=True)
    region = models.CharField(max_length=12, blank=True)
    status = models.CharField(max_length=16)
    request_id = models.UUIDField(default=uuid.uuid4, unique=True)
    permit = models.ForeignKey(Permit, null=True, on_delete=models.RESTRICT)

    class Meta:
        ordering = ["-observed"]


class Incident(models.Model):
    REASONS = [
        ("permit", "No valid permit"),
        ("time", "Time limit"),
        ("zone", "Prohibited area"),
        ("safety", "Access or fire lane"),
        ("other", "Other parking rule"),
    ]
    observation = models.OneToOneField(Check, on_delete=models.CASCADE, related_name="incident")
    reason = models.CharField(max_length=12, choices=REASONS)
    notes = models.TextField(blank=True)
    slip = models.CharField(max_length=40, blank=True)
    delivered = models.BooleanField(default=False)
    image = models.BinaryField(blank=True, default=bytes)
    image_hash = models.CharField(max_length=64, blank=True)
    due_review = models.BooleanField(default=False)
    window_months = models.PositiveSmallIntegerField(default=12)
    threshold = models.PositiveSmallIntegerField(default=3)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    voided = models.BooleanField(default=False)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.RESTRICT, null=True)
    decision = models.TextField(blank=True)

    class Meta:
        ordering = ["-observation__observed"]


class Event(models.Model):
    site = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="events")
    at = models.DateTimeField(default=timezone.now)
    actor = models.CharField(max_length=160)
    action = models.CharField(max_length=60)
    detail = models.TextField(blank=True)

    class Meta:
        ordering = ["-at"]


class ShiftReview(models.Model):
    OUTCOMES = [
        ("follow_up", "Follow up"),
        ("excused", "Approved exception"),
        ("checked", "Reviewed"),
    ]
    site = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="shift_reviews")
    shift_start = models.DateTimeField()
    outcome = models.CharField(max_length=16, choices=OUTCOMES)
    note = models.TextField()
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.RESTRICT)
    at = models.DateTimeField(default=timezone.now)
    request_id = models.UUIDField(unique=True, default=uuid.uuid4)

    class Meta:
        ordering = ["-at", "-pk"]
        indexes = [models.Index(fields=["site", "shift_start"])]


class Throttle(models.Model):
    key = models.CharField(max_length=64, unique=True)
    since = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
