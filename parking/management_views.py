import csv
from datetime import date

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .access import current_cards, origin, scoped, store_cards
from .forms import ShiftReviewForm
from .models import Check, Incident, Permit, ShiftReview
from .services import (
    active,
    cases,
    change_access,
    current_shift_day,
    log,
    shift_report,
    shift_start,
    unexpired,
)


def page(request, query, n=30):
    return Paginator(query, n).get_page(request.GET.get("page"))


@scoped("manager")
def dashboard(request, slug):
    site = request.site
    current = active(site)
    shifts = shift_report(site)
    queue = cases(site).filter(voided=False, due_review=True, reviewed_at=None)
    return render(
        request,
        "dashboard.html",
        {
            "total": site.homes.count(),
            "active": current.count(),
            "unique": current.order_by().values("home_id").distinct().count(),
            "checks": sum(day["total"] for day in shifts),
            "coverage": shifts[0],
            "queue": queue.count(),
            "recent": cases(site)[:4],
            "cards": len(current_cards(request)),
            "latest": current.order_by("end").select_related("home")[:5],
            "portal_url": origin(request, "resident", slug),
        },
    )


@scoped("manager")
def homes(request, slug):
    site = request.site
    q = request.GET.get("q", "").strip()[:80]
    data = site.homes.all()
    if q:
        data = data.filter(Q(label__icontains=q) | Q(permits__plate__icontains=q)).distinct()
    rows = page(request, data, 20)
    current = unexpired(site).filter(home__in=rows.object_list)
    by_home = {}
    for p in current:
        by_home.setdefault(p.home_id, []).append(p)
    for row in rows:
        row.bookings = by_home.get(row.pk, [])
    return render(request, "homes.html", {"q": q, "rows": rows, "total": site.homes.count()})


@scoped("manager")
@require_POST
def access_change(request, slug, pk):
    get_object_or_404(request.site.homes, pk=pk)
    action = request.POST.get("action")
    if action not in ("suspend", "restore", "move", "rotate"):
        raise Http404
    value = change_access(request.site, pk, request.user, action)
    if value:
        store_cards(request, request.site, [[request.site.homes.get(pk=pk).label, value]])
        return redirect("kit", slug)
    messages.success(request, "Household access updated. Existing permits are unchanged.")
    return redirect("homes", slug)


@scoped("manager")
@require_POST
@transaction.atomic
def staff_end(request, slug, pk):
    permit = get_object_or_404(unexpired(request.site), pk=pk)
    permit.ended = timezone.now()
    permit.save(update_fields=["ended"])
    log(request.site, request.user, "Manager ended permit", f"{permit.home.label} · Permit {pk}")
    messages.success(request, "Permit ended.")
    return redirect("homes", slug)


@scoped("manager")
def incidents(request, slug):
    rows = cases(request.site)
    q = request.GET.get("q", "").strip()[:40]
    if q:
        rows = rows.filter(Q(observation__plate__icontains=q) | Q(slip__icontains=q))
    pending = request.GET.get("pending") == "1"
    if pending:
        rows = rows.filter(voided=False, due_review=True, reviewed_at=None)
    return render(
        request, "incidents.html", {"rows": page(request, rows), "q": q, "pending": pending}
    )


@scoped("manager")
def case_detail(request, slug, pk):
    case = get_object_or_404(cases(request.site), pk=pk)
    if request.method == "POST":
        decision = request.POST.get("decision", "").strip()
        action = request.POST.get("action")
        if not decision or len(decision) > 1200 or action not in ("void", "review"):
            messages.error(request, "Add a review note of up to 1,200 characters.")
        else:
            with transaction.atomic():
                if not Incident.objects.filter(
                    pk=pk, voided=False, reviewed_at=case.reviewed_at
                ).update(
                    voided=action == "void",
                    reviewed_at=timezone.now(),
                    reviewer=request.user,
                    decision=decision,
                ):
                    messages.error(request, "This review changed. Check the updated record.")
                else:
                    log(
                        request.site,
                        request.user,
                        "Case voided" if action == "void" else "Case reviewed",
                        f"Case {pk} · {decision}",
                    )
                    messages.success(request, "Review saved. No external action was taken.")
            return redirect("case", slug, pk)
    history = (
        cases(request.site)
        .filter(
            observation__plate=case.observation.plate, observation__region=case.observation.region
        )
        .exclude(pk=pk)
    )
    return render(request, "case.html", {"case": case, "history": history[:15]})


def report_filter(site, request):
    days = {"7": 7, "14": 14, "28": 28}.get(request.GET.get("days"), 7)
    today = current_shift_day(site)
    try:
        ending = date.fromisoformat(request.GET["end"]) if request.GET.get("end") else today
        if ending < date(1900, 1, 1) or ending > today:
            raise ValueError
    except ValueError as exc:
        raise Http404 from exc
    return days, ending, today


@scoped("manager", "board")
def reports(request, slug):
    site = request.site
    days, ending, today = report_filter(site, request)
    shifts = shift_report(site, days, ending)
    since = shifts[-1]["start"]
    rows = cases(site).filter(
        observation__observed__gte=since,
        observation__observed__lt=shifts[0]["end"],
        observation__observed__lte=timezone.now(),
    )
    completed = [r for r in shifts if r["expected"] and not r["ongoing"]]
    return render(
        request,
        "reports.html",
        {
            "shifts": shifts,
            "days": days,
            "since": since,
            "ending": ending,
            "today": today,
            "checks": sum(day["total"] for day in shifts),
            "incidents": rows.filter(voided=False).count(),
            "warnings": rows.filter(voided=False, delivered=True).count(),
            "voided": rows.filter(voided=True).count(),
            "expected": len(completed),
            "unknown": sum(not r["visited"] for r in completed),
            "partial": sum(bool(r["visited"]) and bool(r["unknown"]) for r in completed),
            "events": site.events.all()[:12] if request.role == "manager" else [],
        },
    )


@scoped("manager", "board")
def coverage_csv(request, slug):
    days, ending, _ = report_filter(request.site, request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="coverage-{ending.isoformat()}.csv"'
    output = csv.writer(response)
    output.writerow(
        [
            "shift_start",
            "shift_end",
            "in_progress",
            "expected_by_current_schedule",
            "vehicle_checks",
            "distinct_vehicles",
            "repeat_checks",
            "empty_visits",
            "areas_logged",
            "areas_without_entry",
            "incidents",
            "flagged",
            "flagged_reviewed",
            "review_status",
        ]
    )
    for r in shift_report(request.site, days, ending):
        output.writerow(
            [
                r["start"].isoformat(),
                r["end"].isoformat(),
                r["ongoing"],
                r["expected"],
                r["total"],
                r["distinct"],
                r["repeats"],
                r["empty"],
                safe_cell(" | ".join(r["visited"])),
                safe_cell(" | ".join(r["unknown"])),
                r["incidents"],
                r["escalations"],
                r["reviewed"],
                r["review"],
            ]
        )
    return response


@scoped("manager")
def shift_review(request, slug, day):
    site = request.site
    try:
        chosen = date.fromisoformat(day)
        if chosen < date(1900, 1, 1) or chosen > current_shift_day(site):
            raise ValueError
    except ValueError as exc:
        raise Http404 from exc
    start = shift_start(site, chosen)
    form = ShiftReviewForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if not site.memberships.filter(user=request.user, role="manager").exists():
                raise Http404
            if not ShiftReview.objects.filter(request_id=form.cleaned_data["request_id"]).exists():
                review = site.shift_reviews.create(
                    shift_start=start, reviewer=request.user, **form.cleaned_data
                )
                log(
                    site,
                    request.user,
                    "Patrol day reviewed",
                    f"{chosen} · {review.get_outcome_display()}",
                )
        messages.success(request, "Review saved. Original patrol records are unchanged.")
        return redirect("shift_review", slug, chosen.isoformat())
    return render(
        request,
        "shift_review.html",
        {
            "form": form,
            "row": shift_report(site, 1, chosen)[0],
            "notes": site.shift_reviews.filter(shift_start=start).select_related("reviewer"),
        },
    )


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@scoped("manager")
@require_POST
def export(request, slug, kind):
    site = request.site
    choices = {
        "homes": (site.homes, ["id", "label", "suspended", "created"]),
        "permits": (
            Permit.objects.filter(home__site=site),
            ["id", "home__label", "plate", "region", "start", "end", "issued", "ended", "source"],
        ),
        "checks": (
            Check.objects.filter(zone__site=site),
            [
                "id",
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
