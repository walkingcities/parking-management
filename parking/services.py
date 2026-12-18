"""Parking rules. All check-and-write operations take the SQLite writer lock first."""

import base64
import calendar
import hashlib
import hmac
import io
import re
import secrets
import unicodedata
import warnings
from collections import Counter
from datetime import UTC, datetime, time, timedelta

import segno
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import Check, Event, GuestLink, Household, Incident, Permit, Property, Throttle, Zone

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def digest(kind, value):
    return hmac.new(settings.SECRET_KEY.encode(), f"{kind}:{value}".encode(), "sha256").hexdigest()


def code():
    return "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))


def home_hash(value):
    return digest("household", value.upper().replace("-", "").replace(" ", ""))


def qr(value):
    buf = io.BytesIO()
    segno.make(value, micro=False, error="m").save(buf, kind="png", scale=7, border=4)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def log(site, actor, action, detail=""):
    Event.objects.create(site=site, actor=str(actor), action=action, detail=detail)


@transaction.atomic
def limited(bucket, key, maximum=10, minutes=10):
    now = timezone.now()
    row, _ = Throttle.objects.get_or_create(key=digest(bucket, key), defaults={"since": now})
    if now >= row.since + timedelta(minutes=minutes):
        row.attempts = 0
        row.since = now
    row.attempts += 1
    row.save()
    return row.attempts > maximum


def refund_attempt(bucket, key):
    """Successful logins must not exhaust a shared network's failure allowance."""
    Throttle.objects.filter(key=digest(bucket, key), attempts__gt=0).update(
        attempts=F("attempts") - 1
    )


def normalize(value):
    """Keep digits and letters distinct, including non-Latin identifiers."""
    v = unicodedata.normalize("NFKC", value).strip().upper()
    if any(not (ch.isalnum() or ch in " -") for ch in v):
        raise ValidationError("Use letters, numbers, spaces or hyphens.")
    return re.sub(r"[ -]", "", v)


@transaction.atomic
def add_homes(site, labels, actor):
    existing = {v.casefold() for v in site.homes.values_list("label", flat=True)}
    homes, cards = [], []
    for label in labels:
        if label.casefold() in existing:
            continue
        value = code()
        homes.append(Household(site=site, label=label, digest=home_hash(value)))
        existing.add(label.casefold())
        cards.append([label, value])
    Household.objects.bulk_create(homes)
    if cards:
        log(site, actor, "Households added", f"{len(cards)} new households")
    return cards


@transaction.atomic
def save_zones(site, rows):
    site.zones.update(active=False)
    for name, hours in rows:
        Zone.objects.update_or_create(
            site=site, name=name, defaults={"hours": hours, "active": True}
        )


@transaction.atomic
def change_access(site, home_id, actor, action):
    home = site.homes.get(pk=home_id)
    value = None
    if action in ("rotate", "move"):
        value = code()
        home.digest = home_hash(value)
        if action == "move":
            home.permits.filter(ended__isnull=True, end__gt=timezone.now()).update(
                ended=timezone.now()
            )
    elif action in ("suspend", "restore"):
        home.suspended = action == "suspend"
    else:
        raise ValidationError("Select an access action.")
    home.generation += 1
    home.save()
    home.invites.update(used=True)
    log(
        site,
        actor,
        {
            "rotate": "Code replaced",
            "move": "Occupancy changed",
            "suspend": "Access paused",
            "restore": "Access restored",
        }[action],
        home.label,
    )
    return value


def unexpired(site, at=None):
    at = at or timezone.now()
    return Permit.objects.filter(home__site=site, ended__isnull=True, end__gt=at)


def active(site, at=None):
    at = at or timezone.now()
    return unexpired(site, at).filter(start__lte=at)


def peak(periods):
    """Sweep half-open intervals. Releases sort before arrivals at the same instant."""
    points = [(a, 1) for a, _ in periods] + [(b, -1) for _, b in periods]
    used = maximum = 0
    for _, delta in sorted(points):
        used += delta
        maximum = max(maximum, used)
    return maximum


def next_opening(site, home, hours, now=None):
    """Earliest continuous household opening, including reservations still to come."""
    now = (now or timezone.now()).astimezone(UTC)
    changes = Counter()
    for start, end in unexpired(site, now).filter(home=home).values_list("start", "end"):
        changes[max(now, start)] += 1
        changes[end] -= 1
    candidate = now
    count = 0
    length = timedelta(hours=hours)
    for instant, delta in sorted(changes.items()):
        if count >= site.capacity:
            candidate = instant
        elif instant - candidate >= length:
            break
        count += delta
    return candidate if now < candidate <= now + timedelta(days=365) else None


def check_new_capacity(site, capacity):
    by_home = {}
    for home, start, end in unexpired(site).values_list("home_id", "start", "end"):
        by_home.setdefault(home, []).append((max(timezone.now(), start), end))
    if any(peak(rows) > capacity for rows in by_home.values()):
        raise ValidationError(
            "Some households already have more overlapping permits. Resolve those bookings first."
        )


@transaction.atomic
def register(
    home, data, *, generation, actor="Resident", invite=None, replace=None, source="resident"
):
    home = Household.objects.select_related("site").get(pk=home.pk)
    site = home.site
    now = timezone.now()
    if home.suspended or generation != home.generation:
        raise ValidationError("Household access changed. Ask the manager for help.")
    prior = Permit.objects.filter(request_id=data["request_id"]).first()
    if prior:
        if (
            prior.home_id == home.pk
            and prior.plate == data["plate"]
            and prior.region == data["region"]
            and not invite
            and not prior.ended
            and prior.end > now
            and prior.source == source
            and prior.end - prior.start == timedelta(hours=data["hours"])
            and (not data.get("start") or prior.start == data["start"].astimezone(UTC))
        ):
            return prior
        raise ValidationError("This form was already submitted. Refresh and check your permits.")
    if invite:
        invite = GuestLink.objects.filter(
            pk=invite.pk, home=home, used=False, generation=generation, expires__gt=now
        ).first()
        if not invite:
            raise ValidationError("This guest invitation has expired or has already been used.")
    start = data.get("start") or now
    hours = data["hours"]
    allowed = site.max_hours
    if invite:
        allowed = min(invite.hours, site.guest_hours, allowed)
    if not 1 <= hours <= allowed:
        raise ValidationError(f"Choose a stay of 1 to {allowed} hours.")
    if (
        start.year not in (now.year - 1, now.year, now.year + 1)
        or start < now - timedelta(minutes=1)
        or start > now + timedelta(days=365)
    ):
        raise ValidationError("Choose a start time within the next year.")
    start = max(start, now).astimezone(UTC)
    end = start + timedelta(hours=hours)
    if replace:
        previous = active(site, now).filter(pk=replace.pk, home=home).first()
        if not previous or invite or data.get("start"):
            raise ValidationError(
                "The previous permit is no longer active. Review your passes first."
            )
        previous.ended = now
        previous.save(update_fields=["ended"])
    overlap = Permit.objects.filter(
        home__site=site, ended__isnull=True, start__lt=end, end__gt=start
    )
    if overlap.filter(plate=data["plate"], region=data["region"]).exists():
        raise ValidationError(
            "This vehicle already has a permit for some of this time. Check its dates or ask the manager."
        )
    periods = list(overlap.filter(home=home).values_list("start", "end"))
    if peak([*periods, (start, end)]) > site.capacity:
        raise ValidationError(
            f"This home has reached its limit of {site.capacity} for part of this stay. Choose a later start or change an existing permit."
        )
    permit = Permit.objects.create(
        home=home,
        start=start,
        end=end,
        plate=data["plate"],
        region=data["region"],
        source=source,
        issued=now,
        request_id=data["request_id"],
    )
    if invite:
        invite.used = True
        invite.save(update_fields=["used"])
    log(
        site,
        actor,
        "Vehicle switched" if replace else "Permit registered",
        f"{home.label} · Permit {permit.pk}" + (f" replaces {replace.pk}" if replace else ""),
    )
    return permit


def history_cutoff(site, now):
    wall = now.astimezone(site.zoneinfo)
    year, month = divmod(wall.year * 12 + wall.month - 1 - site.months, 12)
    day = min(wall.day, calendar.monthrange(year, month + 1)[1])
    return wall.replace(year=year, month=month + 1, day=day).astimezone(UTC)


def cases(site):
    return (
        Incident.objects.filter(observation__zone__site=site)
        .defer("image")
        .select_related("observation__agent", "observation__zone")
    )


def lookup(site, plate, region, now=None):
    now = now or timezone.now()
    matches = active(site, now).filter(plate=plate)
    permit = matches.filter(region=region).first() if region else None
    uncertain = not region or (not permit and matches.filter(region="").exists())
    if uncertain:
        status = "uncertain"
    elif permit:
        status = "valid"
    else:
        status = "missing"
    history = cases(site).filter(
        observation__plate=plate,
        observation__region=region,
        voided=False,
        observation__observed__gt=history_cutoff(site, now),
        observation__observed__lte=now,
    )
    if not region:
        history = history.none()
    return {
        "plate": plate,
        "region": region,
        "at": now,
        "status": status,
        "permit": permit,
        "history": history,
        "count": history.count(),
        "delivered": history.filter(delivered=True).count(),
    }


def sanitize_image(file):
    if not file:
        return b""
    if file.size > 8 * 1024**2:
        raise ValidationError("Photo is larger than 8 MB. Try a smaller JPEG, PNG or WebP.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(file, formats=["JPEG", "PNG", "WEBP"]) as image:
                if image.width * image.height > 20_000_000:
                    raise ValidationError("Use a photo under 20 megapixels.")
                image.thumbnail((1800, 1800))
                image = ImageOps.exif_transpose(image).convert("RGB")
                # New image with no EXIF, GPS or user-supplied metadata.
                clean = Image.new("RGB", image.size)
                clean.paste(image)
                result = io.BytesIO()
                clean.save(result, format="JPEG", quality=85)
                return result.getvalue()
        except (
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
            UnidentifiedImageError,
            OSError,
            ValueError,
        ) as exc:
            raise ValidationError("Use a valid JPEG, PNG or WebP photo.") from exc


@transaction.atomic
def record(site, user, data, mode):
    site = Property.objects.get(pk=site.pk)
    now = timezone.now()
    zone = site.zones.filter(pk=data["zone"].pk, active=True).first()
    if not zone:
        raise ValidationError("The zone changed. Start a new lookup.")
    if Check.objects.filter(request_id=data["request_id"]).exists():
        raise ValidationError("This check has already been recorded.")
    is_empty = mode == "empty"
    result = {} if is_empty else lookup(site, data["plate"], data["region"], now)
    if mode == "incident":
        if result["status"] == "uncertain":
            raise ValidationError("Verify the issuing region and exact plate first.")
        if result["status"] == "valid" and data["reason"] == "permit":
            raise ValidationError("A valid permit now exists. Refresh the lookup.")
        duplicate = result["history"].filter(observation__observed__gte=now - timedelta(hours=1))
        if duplicate.exists():
            raise ValidationError(
                "A report already exists for this vehicle in the last hour. Ask a manager to review it."
            )
    check = Check.objects.create(
        zone=zone,
        agent=user,
        plate="" if is_empty else data["plate"],
        region="" if is_empty else data["region"],
        observed=now,
        status=result.get("status", "empty"),
        permit=result.get("permit"),
        request_id=data["request_id"],
    )
    if mode != "incident":
        return None
    image = data["image"]
    needs_review = result["count"] + 1 >= site.threshold
    incident = Incident.objects.create(
        observation=check,
        reason=data["reason"],
        notes=data["notes"],
        delivered=data["delivered"],
        slip=data["slip"],
        image=image,
        image_hash=hashlib.sha256(image).hexdigest() if image else "",
        threshold=site.threshold,
        window_months=site.months,
        due_review=needs_review,
    )
    log(site, user, "Incident recorded", f"Case {incident.pk} · {zone.name}")
    return incident


def shift_start(site, day):
    # Fold zero chooses the first occurrence in autumn. The UTC round trip maps
    # nonexistent local hours to the first corresponding time after a spring gap.
    local = datetime.combine(day, time(site.shift_hour), site.zoneinfo)
    return local.astimezone(UTC).astimezone(site.zoneinfo)


def current_shift_day(site, now=None):
    now = now or timezone.now()
    day = timezone.localtime(now, site.zoneinfo).date()
    if now.astimezone(UTC) < shift_start(site, day).astimezone(UTC):
        day -= timedelta(days=1)
    return day


def shift_report(site, days=7, ending=None):
    now = timezone.now()
    ending = ending or current_shift_day(site, now)
    first = ending - timedelta(days=days - 1)
    boundaries = [shift_start(site, first + timedelta(days=i)) for i in range(days + 1)]
    zones = list(site.zones.all())
    records = (
        Check.objects.filter(
            zone__site=site,
            observed__gte=boundaries[0],
            observed__lt=boundaries[-1],
            observed__lte=now,
        )
        .order_by("observed")
        .values_list(
            "observed",
            "zone_id",
            "plate",
            "region",
            "status",
            "incident__voided",
            "incident__due_review",
            "incident__reviewed_at",
        )
        .iterator()
    )
    current = next(records, None)
    reviews = {}
    for review in site.shift_reviews.filter(
        shift_start__gte=boundaries[0], shift_start__lt=boundaries[-1]
    ).only("shift_start", "outcome"):
        reviews.setdefault(review.shift_start, review.get_outcome_display())
    rows = []
    for i in range(days):
        start, end = boundaries[i : i + 2]
        limit = end.astimezone(UTC)
        seen, vehicles = set(), set()
        total = empty = incidents = escalations = reviewed = 0
        while current and current[0] < limit:
            _, zone, plate, region, status, voided, flagged, decision = current
            seen.add(zone)
            if plate:
                vehicles.add((plate, region))
                total += 1
            empty += int(status == "empty")
            if voided is False:
                incidents += 1
                escalations += int(flagged)
                reviewed += int(flagged and decision is not None)
            current = next(records, None)
        day = first + timedelta(days=i)
        rows.append(
            {
                "day": day,
                "start": start,
                "end": end,
                "ongoing": now < limit,
                "before_launch": limit <= site.created,
                "expected": day.weekday() in site.patrol_days
                and site.created <= start.astimezone(UTC),
                "total": total,
                "distinct": len(vehicles),
                "repeats": total - len(vehicles),
                "empty": empty,
                "incidents": incidents,
                "escalations": escalations,
                "reviewed": reviewed,
                "visited": [z.name for z in zones if z.pk in seen],
                "unknown": [z.name for z in zones if z.active and z.pk not in seen],
                "review": reviews.get(start.astimezone(UTC), ""),
            }
        )
    return list(reversed(rows))
