import csv
import json
import secrets

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .access import current_cards, origin, scoped, staff, store_cards
from .forms import TEMPLATES, PolicyForm, ProfileForm, RosterForm
from .models import Membership, Property
from .services import add_homes, check_new_capacity, log, qr, save_zones


def defaults(kind):
    _, _, capacity, max_hours, guest_hours, threshold = TEMPLATES[kind]
    return dict(
        capacity=capacity,
        max_hours=max_hours,
        guest_hours=guest_hours,
        threshold=threshold,
        months=12,
    )


def review_rows(data, site=None):
    existing = {h.casefold() for h in site.homes.values_list("label", flat=True)} if site else set()
    new = [label for label in data["units"] if label.casefold() not in existing]
    return {
        "units": new,
        "duplicates": data["duplicates"],
        "skipped": len(data["units"]) - len(new),
        "nonce": secrets.token_urlsafe(16),
    }


DEMO_ZONES = {"Courtyard", "Garden gate", "North row", "Visitor lot", "South lot", "East garage"}


def read_demo_settings(upload):
    """Accept only sample configuration. Keep all four setup steps mandatory."""
    if not upload or upload.size > 4096:
        raise ValueError
    plan = json.loads(upload.read().decode("utf-8"))
    limits = {"homes": (3, 2500), "hours": (1, 168), "capacity": (1, 8)}
    if not isinstance(plan, dict) or set(plan) != {"format", "kind", "zones", *limits}:
        raise ValueError
    kind, zones = plan["kind"], plan["zones"]
    if plan["format"] != "walkingcities-1" or not isinstance(kind, str) or kind not in TEMPLATES:
        raise ValueError
    for key, (low, high) in limits.items():
        if type(plan[key]) is not int or not low <= plan[key] <= high:
            raise ValueError
    if (
        not isinstance(zones, list)
        or not zones
        or not all(isinstance(z, str) and z in DEMO_ZONES for z in zones)
        or len(set(zones)) != len(zones)
    ):
        raise ValueError
    policy = defaults(kind)
    policy.update(
        capacity=plan["capacity"],
        guest_hours=plan["hours"],
        max_hours=max(policy["max_hours"], plan["hours"]),
        areas="\n".join(zones),
    )
    return {"demo_kind": kind, "demo_homes": plan["homes"], "policy_raw": policy}


@staff
@require_POST
def demo_settings(request):
    if not request.user.is_staff:
        raise PermissionDenied
    try:
        draft = read_demo_settings(request.FILES.get("settings"))
    except (ValueError, RecursionError):
        messages.error(
            request,
            "Couldn’t read these settings. Save a new settings file from the demo and try again.",
        )
    else:
        request.session["draft"] = draft
        messages.success(
            request,
            "Demo settings loaded. Add your property details and review the rules before launch.",
        )
    return redirect("setup", 1)


@staff
def setup(request, step):
    if not request.user.is_staff:
        raise PermissionDenied
    draft = request.session.get("draft", {})
    saved = "profile" in draft
    if step not in (1, 2, 3, 4):
        raise Http404
    for idx, key in enumerate(("profile", "policy", "roster"), 1):
        if idx < step and key not in draft:
            return redirect("setup", idx)
    form = None
    if step == 4 and request.method == "POST":
        if request.POST.get("nonce") != draft["roster"]["nonce"]:
            return redirect("setup", 4)
        info = draft["profile"]
        policy = draft["policy"].copy()
        zones = policy.pop("areas")
        with transaction.atomic():
            # A back button or simultaneous retry must not create a second property.
            site, fresh = Property.objects.get_or_create(
                slug=draft["slug"], defaults={**info, **policy}
            )
            if fresh:
                save_zones(site, zones)
                Membership.objects.create(user=request.user, site=site, role="manager")
                cards = add_homes(site, draft["roster"]["units"], request.user)
                store_cards(request, site, cards)
                log(site, request.user, "Property created")
            elif not site.memberships.filter(user=request.user).exists():
                raise PermissionDenied
        request.session.pop("draft", None)
        return redirect("kit", site.slug)
    if step == 1:
        form = ProfileForm(
            request.POST or None, initial=draft.get("profile", {"kind": draft.get("demo_kind")})
        )
    elif step == 2:
        form = PolicyForm(
            request.POST or None,
            initial=draft.get("policy_raw") or defaults(draft["profile"]["kind"]),
        )
    elif step == 3:
        labels = draft.get("roster", {}).get("units")
        if labels is None:
            labels = [f"Home {101 + i}" for i in range(draft.get("demo_homes", 0))]
        form = RosterForm(
            request.POST or None,
            request.FILES or None,
            initial={"labels": "\n".join(labels)},
        )
    if form and request.method == "POST" and form.is_valid():
        info = form.cleaned_data
        if step == 1:
            if draft.get("profile", {}).get("kind", draft.get("demo_kind")) != info["kind"]:
                draft.pop("policy_raw", None)
                draft.pop("policy", None)
            draft["profile"] = info
            draft.setdefault("slug", secrets.token_hex(8))
        elif step == 2:
            draft["policy"] = info
            draft["policy_raw"] = {**info, "areas": request.POST["areas"]}
        else:
            draft["roster"] = review_rows(info)
        request.session["draft"] = draft
        return redirect("setup", step + 1)
    return render(
        request,
        "setup.html",
        {
            "form": form,
            "step": step,
            "draft": draft,
            "saved": saved,
            "roster": draft.get("roster"),
            "templates": TEMPLATES,
        },
    )


@staff
def sample_csv(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="example-households.csv"'
    csv.writer(response).writerows([["unit"], ["Home 101"], ["Home 102"], ["Home 103"]])
    return response


@scoped("manager")
def kit(request, slug):
    url = origin(request, "resident", slug)
    cards = current_cards(request)
    return render(
        request,
        "kit.html",
        {
            "portal_url": url,
            "image": qr(url),
            "cards": cards,
            "local_only": not url.startswith("https://"),
            "zones": request.site.zones.filter(active=True),
        },
    )


@scoped("manager")
@require_POST
def forget(request, slug):
    request.session.pop("cards", None)
    messages.success(request, "Printable codes cleared from this session.")
    return redirect("dashboard", slug)


@scoped("manager")
def roster(request, slug):
    site = request.site
    pending = request.session.get("import", {})
    if pending.get("site") != site.pk:
        pending = {}
    form = RosterForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if request.POST.get("save"):
            if not pending or pending["nonce"] != request.POST.get("save"):
                messages.error(request, "The preview expired. Please check the file again.")
                return redirect("roster", slug)
            cards = add_homes(site, pending["units"], request.user)
            request.session.pop("import", None)
            if cards:
                store_cards(request, site, cards)
                return redirect("kit", slug)
            messages.info(request, "Every home is already on your list.")
            return redirect("homes", slug)
        if form.is_valid():
            pending = {"site": site.pk, **review_rows(form.cleaned_data, site)}
            request.session["import"] = pending
            return redirect("roster", slug)
        pending = {}
    if request.GET.get("edit"):
        pending = {}
    return render(request, "roster.html", {"form": form, "roster": pending})


@scoped("manager")
def settings_page(request, slug):
    site = request.site
    areas = "\n".join(
        z.name + (f", {z.hours}" if z.hours else "") for z in site.zones.filter(active=True)
    )
    info = ProfileForm(request.POST or None, initial=vars(site))
    policy = PolicyForm(request.POST or None, initial={**vars(site), "areas": areas})
    if request.method == "POST" and info.is_valid() and policy.is_valid():
        try:
            with transaction.atomic():
                check_new_capacity(site, policy.cleaned_data["capacity"])
                values = {**info.cleaned_data, **policy.cleaned_data}
                save_zones(site, values.pop("areas"))
                changed = []
                for key, value in values.items():
                    if value != getattr(site, key):
                        changed.append(key)
                    setattr(site, key, value)
                site.save()
                log(
                    site,
                    request.user,
                    "Property settings saved",
                    ", ".join(changed + (["zones"] if areas != request.POST.get("areas") else [])),
                )
        except ValidationError as exc:
            policy.add_error(None, exc)
        else:
            messages.success(request, "Rules updated. Existing permit end times are unchanged.")
            return redirect("settings", slug)
    return render(request, "settings.html", {"profile": info, "policy": policy})
