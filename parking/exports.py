"""Portable property data only. Never include session, sign-in or recovery credentials."""

import csv
import hashlib
import json
import tempfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from .access import scoped
from .models import Check, Permit, Property
from .services import cases, log


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def tables(site):
    return {
        "zones": (site.zones, ["id", "name", "hours", "active"]),
        "homes": (site.homes, ["id", "label", "suspended", "created"]),
        "permits": (
            Permit.objects.filter(home__site=site),
            [
                "id",
                "home_id",
                "home__label",
                "plate",
                "region",
                "start",
                "end",
                "issued",
                "ended",
                "source",
            ],
        ),
        "checks": (
            Check.objects.filter(zone__site=site),
            [
                "id",
                "zone_id",
                "zone__name",
                "plate",
                "region",
                "observed",
                "agent__username",
                "status",
                "permit_id",
            ],
        ),
        "incidents": (
            cases(site),
            [
                "id",
                "observation_id",
                "observation__observed",
                "observation__plate",
                "observation__region",
                "reason",
                "notes",
                "slip",
                "delivered",
                "image_hash",
                "threshold",
                "window_months",
                "due_review",
                "reviewed_at",
                "reviewer__username",
                "decision",
                "voided",
            ],
        ),
        "reviews": (
            site.shift_reviews,
            ["id", "shift_start", "outcome", "note", "reviewer__username", "at"],
        ),
        "audit": (site.events, ["id", "at", "actor", "action", "detail"]),
    }


@scoped("manager")
@require_POST
def export(request, slug, kind):
    site = request.site
    choices = tables(site)
    if kind not in choices:
        raise Http404
    queryset, fields = choices[kind]
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{kind}.csv"'
    output = csv.writer(response)
    output.writerow(fields)
    for row in queryset.values_list(*fields).iterator():
        output.writerow([safe_cell(v) for v in row])
    log(site, request.user, "CSV export", kind)
    return response


class SnapshotError(Exception):
    pass


class ArchiveText:
    def __init__(self, sink):
        self.sink = sink
        self.hash = hashlib.sha256()

    def write(self, text):
        chunk = text.encode("utf-8")
        self.hash.update(chunk)
        self.sink.write(chunk)
        return len(text)


@transaction.atomic
def write_tables(archive, site, actor, images):
    current = Property.objects.get(pk=site.pk)
    if not current.memberships.filter(user=actor, role="manager").exists():
        raise PermissionDenied
    facts = {
        "format": 1,
        "exported": timezone.now().isoformat(),
        "photos_included": images,
        "property": {
            key: getattr(current, key)
            for key in (
                "name",
                "kind",
                "contact",
                "map_url",
                "tz",
                "region",
                "capacity",
                "max_hours",
                "guest_hours",
                "threshold",
                "months",
                "rules",
                "shift_hour",
                "patrol_days",
            )
        },
        "files": {},
    }
    for table, (query, fields) in tables(current).items():
        filename = table + ".csv"
        count = 0
        with archive.open(filename, "w", force_zip64=True) as binary:
            text = ArchiveText(binary)
            output = csv.writer(text)
            output.writerow(fields)
            for row in query.values_list(*fields).iterator():
                output.writerow([safe_cell(v) for v in row])
                count += 1
            facts["files"][filename] = {"sha256": text.hash.hexdigest(), "records": count}
    photos = (
        dict(cases(current).exclude(image_hash="").values_list("pk", "image_hash"))
        if images
        else {}
    )
    return facts, photos


def write_handoff(target, site, actor, images):
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
        facts, expected = write_tables(archive, site, actor, images)
        if expected:
            # Photos are immutable and can be large. Release the writer lock first,
            # then match each file against the exact table snapshot above.
            blobs = (
                cases(site)
                .exclude(image_hash="")
                .filter(pk__lte=max(expected))
                .values_list("pk", "image")
                .order_by("pk")
            )
            for pk, payload in blobs.iterator(chunk_size=1):
                actual = hashlib.sha256(payload).hexdigest()
                if expected.pop(pk, None) != actual:
                    raise SnapshotError
                filename = f"photos/incident-{pk}.jpg"
                archive.writestr(filename, payload, compress_type=ZIP_STORED)
                facts["files"][filename] = {"sha256": actual, "incident_id": pk}
            if expected:
                raise SnapshotError
        archive.writestr("manifest.json", json.dumps(facts, ensure_ascii=False, indent=2))
        archive.writestr(
            "READ-ME.txt",
            (
                "Private property records. Keep protected and limit access.\n"
                "This handoff is unencrypted. It cannot restore the installation.\n"
                "CSV files use UTF-8, UTC timestamps and a leading apostrophe for spreadsheet safety.\n"
                "IDs join households, permits, checks and incidents within this property.\n"
                "See manifest.json for the policy, counts, SHA-256 hashes and photo inclusion.\n"
                "Photos, when requested, are processed copies named by incident ID.\n"
                "Keep the archive only for the approved retention period.\n"
            ),
        )
    target.seek(0)


@scoped("manager")
@require_POST
def handoff(request, slug):
    if request.POST.get("confirm") != "on":
        messages.error(request, "Confirm that you have a secure destination for the private files.")
        return redirect("reports", slug)
    images = request.POST.get("photos") == "on"
    target = None
    try:
        target = tempfile.TemporaryFile()
        write_handoff(target, request.site, request.user, images)
        if not request.site.memberships.filter(user=request.user, role="manager").exists():
            raise PermissionDenied
        log(
            request.site,
            request.user,
            "Property archive created",
            "With photos" if images else "Without photos",
        )
        response = FileResponse(
            target,
            as_attachment=True,
            filename="private-parking-records.zip",
            content_type="application/zip",
        )
        target = None  # FileResponse owns and closes the file after delivery.
        return response
    except SnapshotError:
        messages.error(
            request,
            "A photo could not be verified. No archive was sent. Contact your installation operator.",
        )
    except OSError:
        messages.error(
            request,
            "Could not prepare the archive. Check temporary storage with the installation operator.",
        )
    finally:
        if target is not None:
            target.close()
    return redirect("reports", slug)
