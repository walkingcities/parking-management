import uuid
from datetime import timedelta

from django.contrib import messages
from django.core import signing
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .access import scoped
from .forms import CheckForm, VehicleForm
from .services import cases, lookup, record


@scoped("patrol", "manager")
def patrol(request, slug):
    site = request.site
    recent = site.zones.filter(active=True)
    area = request.session.get(f"zone-{site.pk}")
    if not any(z.pk == area for z in recent):
        area = recent[0].pk if recent else None
    mode = request.POST.get("mode", "")
    result = None
    search = VehicleForm(initial={"region": site.region})
    empty = CheckForm(site=site, mode="empty", initial={"zone": area})
    form = None
    ticket = None
    if mode == "lookup":
        search = VehicleForm(request.POST)
        if search.is_valid():
            result = lookup(site, **search.cleaned_data)
            ticket = signing.dumps(
                [site.pk, request.user.pk, result["plate"], result["region"], str(uuid.uuid4())],
                salt="patrol",
            )
    elif mode in ("log", "incident", "empty"):
        data = request.POST.copy()
        if mode != "empty":
            ticket = data.get("ticket")
            try:
                a, b, plate, region, request_id = signing.loads(
                    ticket or "", salt="patrol", max_age=300
                )
                if (a, b) != (site.pk, request.user.pk):
                    raise signing.BadSignature
            except (signing.BadSignature, ValueError):
                messages.error(
                    request, "This result expired. Check the plate again before recording."
                )
                return redirect("patrol", slug)
            data["plate"], data["region"] = plate, region
            data["request_id"] = request_id
            result = lookup(site, plate, region)
        submitted = CheckForm(data, request.FILES, site=site, mode=mode)
        if submitted.is_valid():
            try:
                incident = record(site, request.user, submitted.cleaned_data, mode)
            except ValidationError as exc:
                submitted.add_error(None, exc)
            else:
                request.session[f"zone-{site.pk}"] = submitted.cleaned_data["zone"].pk
                if incident:
                    messages.success(
                        request,
                        f"Case #{incident.pk} recorded."
                        + (" Sent for manager review." if incident.due_review else ""),
                    )
                else:
                    messages.success(
                        request, "Empty area logged." if mode == "empty" else "Check recorded."
                    )
                return redirect("patrol", slug)
        if mode == "empty":
            empty = submitted
        elif mode == "incident":
            form = submitted
        else:
            messages.error(
                request, "Check could not be saved. Review the location and try a fresh lookup."
            )
    if result and not form:
        form = CheckForm(
            site=site,
            mode="incident",
            initial={"zone": area, "reason": "zone" if result["status"] == "valid" else "permit"},
        )
    return render(
        request,
        "patrol.html",
        {
            "search": search,
            "result": result,
            "record": form,
            "empty": empty,
            "ticket": ticket,
            "zones": recent,
            "today": request.user.check_set.filter(
                zone__site=site, observed__gte=timezone.now() - timedelta(hours=8)
            ).count(),
        },
    )


@scoped("manager")
def evidence(request, slug, pk):
    case = get_object_or_404(cases(request.site), pk=pk)
    if not case.image_hash:
        return HttpResponse(status=404)
    response = HttpResponse(bytes(case.image), content_type="image/jpeg")
    response["Content-Disposition"] = f'inline; filename="case-{case.pk}.jpg"'
    return response
