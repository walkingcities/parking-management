"""Preview, validate and atomically carry forward a property's live permits."""

import csv
import io
import re
import secrets
from collections import defaultdict
from datetime import UTC, timedelta

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from .access import scoped
from .forms import VehicleForm
from .models import Permit, Property
from .services import log, peak

COLUMNS = {
    "unit": {
        "unit",
        "unit number",
        "unit name",
        "household",
        "home",
        "home label",
        "address",
        "apartment",
        "lot",
        "suite",
        "label",
    },
    "plate": {"plate", "license plate", "licence plate", "plate number", "license plate number"},
    "region": {"region", "state", "province", "country", "plate state", "issuing region"},
    "start": {"start", "starts", "starts at", "start time", "valid from"},
    "end": {"end", "expires", "expires at", "end time", "valid until", "expiration"},
    "status": {"status", "permit status"},
    "ended": {"ended", "ended at", "cancelled at", "canceled at", "revoked at"},
}
LIMIT = 2500
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d\d:\d\d)?$")


class ImportForm(forms.Form):
    upload = forms.FileField(
        label="Permit file",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )

    def clean_upload(self):
        upload = self.cleaned_data["upload"]
        if upload.size > 1024**2:
            raise ValidationError("Please split files larger than 1 MB.")
        try:
            raw = upload.read().decode("utf-8-sig")
            reader = csv.reader(io.StringIO(raw, newline=""), strict=True)
            header = [re.sub("[_ ]+", " ", h.strip().casefold()) for h in next(reader, [])]
            fields = {}
            for name, choices in COLUMNS.items():
                matches = [i for i, h in enumerate(header) if h in choices]
                if not matches and name in ("ended", "status"):
                    continue
                if len(matches) != 1:
                    raise ValidationError(f'Use a single "{name}" header. See the sample file.')
                fields[name] = matches[0]
            rows = []
            for n, row in enumerate(reader, 2):
                if not row or (len(row) == 1 and not row[0].strip()):
                    continue
                if len(row) != len(header):
                    raise ValidationError(
                        f"Row {n} has a different number of columns from the header."
                    )
                if len(rows) >= LIMIT:
                    raise ValidationError("Split the file into groups of up to 2,500 permits.")
                rows.append({"line": n, **{name: row[i].strip() for name, i in fields.items()}})
        except UnicodeError as exc:
            raise ValidationError("Save as UTF-8 CSV, then try again.") from exc
        except csv.Error as exc:
            raise ValidationError("Please check the quotes and commas in your file.") from exc
        if not rows:
            raise ValidationError("Add at least one permit below the headers.")
        return rows


def timestamp(value):
    if not TIMESTAMP.fullmatch(value):
        raise ValidationError("Use YYYY-MM-DD HH:MM in property time, or include a UTC offset.")
    try:
        result = forms.DateTimeField().clean(value)
        return result.astimezone(UTC)
    except (ValidationError, ValueError, OverflowError) as exc:
        raise ValidationError(
            "Check both dates. For a clock change, specify a UTC offset."
        ) from exc


def validate(site, rows, now):
    homes = {h.label.casefold(): h for h in site.homes.all()}
    items, errors, saved = [], [], []
    duplicates, past = [], []
    by_home, by_plate = defaultdict(list), defaultdict(list)
    exact = set()
    for p in Permit.objects.filter(home__site=site, end__gt=now).iterator():
        exact.add((p.home_id, p.plate, p.region, p.start, p.end))
        if not p.ended:
            by_home[p.home_id].append((max(p.start, now), p.end))
            by_plate[p.plate, p.region].append((max(p.start, now), p.end))
    affected, vehicles = {}, {}
    with timezone.override(site.zoneinfo):
        for row in rows:
            n = row["line"]
            try:
                if row.get("ended"):
                    past.append(n)
                    continue
                if row.get("status", "active").casefold() not in {
                    "active",
                    "approved",
                    "scheduled",
                    "valid",
                    "upcoming",
                }:
                    raise ValidationError(
                        "Confirm authorization. Remove revoked, pending and unrecognized statuses."
                    )
                start, end = timestamp(row["start"]), timestamp(row["end"])
                if end <= start:
                    raise ValidationError("End must be after start.")
                if end <= now:
                    past.append(n)
                    continue
                if start > now + timedelta(days=365) or end - start > timedelta(
                    hours=site.max_hours
                ):
                    raise ValidationError(
                        f"Start within a year and limit each stay to {site.max_hours:,} hours. Review the rules first."
                    )
                key = " ".join(row["unit"].split()).casefold()
                home = homes.get(key)
                if not home or home.suspended:
                    raise ValidationError("Match an existing household with access enabled.")
                if "generation" in row and (home.pk, home.generation) != (
                    row["home"],
                    row["generation"],
                ):
                    raise ValidationError(
                        "Household access has changed. Verify the resident and upload again."
                    )
                vehicle = VehicleForm(row)
                if not vehicle.is_valid():
                    raise ValidationError("Check the license plate and issuing region.")
                plate, region = vehicle.cleaned_data["plate"], vehicle.cleaned_data["region"]
                identity = (home.pk, plate, region, start, end)
                if identity in exact:
                    duplicates.append(n)
                    continue
                exact.add(identity)
                interval = (max(start, now), end)
                affected[home.pk] = n
                vehicles[plate, region] = n
                by_home[home.pk].append(interval)
                by_plate[plate, region].append(interval)
                items.append(
                    Permit(
                        home=home,
                        plate=plate,
                        region=region,
                        start=start,
                        end=end,
                        source="import",
                        issued=now,
                    )
                )
                saved.append(
                    dict(
                        line=n,
                        home=home.pk,
                        generation=home.generation,
                        unit=home.label,
                        plate=plate,
                        region=region,
                        start=start.isoformat(),
                        end=end.isoformat(),
                    )
                )
            except ValidationError as exc:
                errors.append(f"Row {n} · {exc.messages[0]}")
                if len(errors) >= 12:
                    break
    for pk, n in affected.items():
        if peak(by_home[pk]) > site.capacity:
            errors.append(
                f"Check row {n} and other permits for this household. Overlapping stays exceed the limit of {site.capacity}."
            )
    for vehicle, n in vehicles.items():
        if peak(by_plate[vehicle]) > 1:
            errors.append(f"Check row {n}. This plate and region have overlapping permits.")
    if errors:
        raise ValidationError(errors[:12])
    return {"items": items, "saved": saved, "duplicates": duplicates, "past": past}


@scoped("manager")
def sample(request, slug):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="example-permits.csv"'
    start = timezone.now().replace(second=0, microsecond=0) + timedelta(hours=1)
    end = start + timedelta(hours=min(request.site.max_hours, 12))
    csv.writer(response).writerows(
        [
            ["unit", "plate", "region", "start", "end"],
            [
                "Home 101",
                "EXAMPLE1",
                request.site.region or "CA",
                timezone.localtime(start).isoformat(),
                timezone.localtime(end).isoformat(),
            ],
        ]
    )
    return response


@scoped("manager")
def import_permits(request, slug):
    site = request.site
    form = ImportForm(request.POST or None, request.FILES or None)
    preview, nonce = None, None
    if request.method == "POST":
        pending = request.session.pop("permit_import", None)
        if "confirm" in request.POST:
            if (
                request.POST.get("approved") != "on"
                or not pending
                or pending["site"] != site.pk
                or request.POST.get("confirm") != pending["nonce"]
                or pending["until"] <= timezone.now().timestamp()
            ):
                messages.error(request, "That preview expired. Please upload the file again.")
                return redirect("import_permits", slug)
            try:
                with transaction.atomic():
                    current = Property.objects.get(pk=site.pk)
                    if (
                        current.tz != pending["tz"]
                        or not current.memberships.filter(
                            user=request.user, role="manager"
                        ).exists()
                    ):
                        raise ValidationError(
                            "Property settings or your role changed. Start again."
                        )
                    result = validate(current, pending["rows"], timezone.now())
                    if result["past"] or result["duplicates"]:
                        raise ValidationError(
                            "The permit list changed after preview. Please check the file again."
                        )
                    created = Permit.objects.bulk_create(result["items"])
                    log(
                        current,
                        request.user,
                        "Permits imported",
                        f"{len(created)} active or scheduled permits",
                    )
            except ValidationError as exc:
                form = ImportForm()
                messages.error(request, "No permits were saved. " + " ".join(exc.messages))
            else:
                messages.success(
                    request,
                    f"Imported {len(created)} permits. Review the results before switching systems.",
                )
                return redirect("homes", slug)
        elif "cancel" in request.POST:
            return redirect("import_permits", slug)
        elif form.is_valid():
            try:
                preview = validate(site, form.cleaned_data["upload"], timezone.now())
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                if preview["items"]:
                    nonce = secrets.token_urlsafe(24)
                    request.session["permit_import"] = {
                        "site": site.pk,
                        "tz": site.tz,
                        "nonce": nonce,
                        "until": timezone.now().timestamp() + 900,
                        "rows": preview["saved"],
                    }
    return render(
        request, "import_permits.html", {"form": form, "preview": preview, "nonce": nonce}
    )
