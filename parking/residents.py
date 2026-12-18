import secrets
from datetime import UTC, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST

from .access import allow_household, origin, remote, resident_home, scoped
from .forms import PermitForm
from .models import GuestLink
from .services import (
    active,
    digest,
    home_hash,
    limited,
    log,
    next_opening,
    qr,
    refund_attempt,
    register,
    unexpired,
)


@scoped()
@sensitive_post_parameters()
def resident(request, slug):
    site = request.site
    home = resident_home(request)
    if request.method == "POST":
        bucket = f"{site.pk}:{remote(request)}"
        if limited("household", bucket, 40, 5):
            messages.error(request, "Please wait five minutes before trying another code.")
        else:
            home = site.homes.filter(
                digest=home_hash(request.POST.get("code", "")[:64]), suspended=False
            ).first()
            if home:
                refund_attempt("household", bucket)
                allow_household(request, home)
                return redirect("resident", slug)
            messages.error(
                request, "Check the code on your welcome card or contact your property manager."
            )
    now = timezone.now()
    permits = list(unexpired(site, now).filter(home=home)) if home else []
    links = home.invites.filter(used=False, expires__gt=timezone.now()) if home else []
    return render(
        request,
        "resident.html",
        {
            "home": home,
            "permits": permits,
            "full": sum(p.start <= now for p in permits) >= site.capacity,
            "invites": links,
            "zones": site.zones.filter(active=True),
        },
    )


@scoped()
@require_POST
def leave(request, slug):
    request.session.pop("home", None)
    request.session.pop("new_invite", None)
    request.session.cycle_key()
    return redirect("resident", slug)


def booking(request, home, *, replace=None, invite=None, assisted=False):
    site = request.site
    maximum = min(site.guest_hours, invite.hours, site.max_hours) if invite else site.max_hours
    initial = {"region": site.region, "hours": min(maximum, 24)}
    data = request.POST.copy() if request.method == "POST" else None
    form = PermitForm(data, maximum=maximum, switch=bool(replace), initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            if not (invite or replace) and data.get("opening") and not data.get("start"):
                offered = next_opening(site, home, form.cleaned_data["hours"])
                if not offered or offered.isoformat() != data["opening"]:
                    raise ValidationError(
                        "Availability changed. Check your start time and try again."
                    )
                form.cleaned_data["start"] = offered
            permit = register(
                home,
                form.cleaned_data,
                generation=home.generation,
                replace=replace,
                invite=invite,
                source="guest" if invite else "manager" if assisted else "resident",
                actor=request.user if assisted else "Guest" if invite else "Resident",
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            if assisted:
                messages.success(
                    request, "Permit registered. Share the end time with the household."
                )
                return redirect("homes", site.slug)
            if invite:
                request.session["receipt"] = permit.pk
                return redirect("receipt", site.slug)
            messages.success(
                request,
                "Vehicle switched. The previous permit has ended."
                if replace
                else "Permit saved. Check the plate and times below.",
            )
            return redirect("resident", site.slug)
    hours = form.cleaned_data.get("hours", initial["hours"]) if form.is_bound else initial["hours"]
    opening = (
        next_opening(site, home, hours)
        if not (invite or replace) and 1 <= hours <= maximum
        else None
    )
    return render(
        request,
        "booking.html",
        {
            "form": form,
            "home": home,
            "guest": invite,
            "previous": replace,
            "maximum": maximum,
            "opening": opening,
            "opening_hours": hours,
            "assisted": assisted,
            "zones": site.zones.filter(active=True),
            "presets": [p for p in (2, 4, 8, 12, 24, 48, 72, 168, 720) if p <= maximum],
        },
    )


@scoped()
def book(request, slug, pk=None):
    home = resident_home(request)
    if not home:
        return redirect("resident", slug)
    previous = get_object_or_404(active(request.site), home=home, pk=pk) if pk else None
    return booking(request, home, replace=previous)


@scoped("manager")
def assist(request, slug, pk):
    return booking(
        request, get_object_or_404(request.site.homes, pk=pk, suspended=False), assisted=True
    )


@scoped()
@require_POST
@transaction.atomic
def end(request, slug, pk):
    home = resident_home(request)
    if not home:
        return redirect("resident", slug)
    permit = get_object_or_404(unexpired(request.site), home=home, pk=pk)
    permit.ended = timezone.now()
    permit.save(update_fields=["ended"])
    log(request.site, "Resident", "Permit ended", f"{home.label} · Permit {permit.pk}")
    messages.success(request, "That permit has ended.")
    return redirect("resident", slug)


@scoped()
def invite_guest(request, slug):
    home = resident_home(request)
    if not home:
        return redirect("resident", slug)
    if request.method == "POST":
        if limited("invites", str(home.pk), 20, 60):
            messages.error(request, "Invitation limit reached. Try again in one hour.")
            return redirect("resident", slug)
        token = secrets.token_urlsafe(32)
        hours = request.POST.get("hours", "")
        if (
            not hours.isascii()
            or not hours.isdigit()
            or len(hours) > 5
            or not 1 <= int(hours) <= request.site.guest_hours
        ):
            messages.error(request, "Choose a guest stay within this property’s limit.")
            return redirect("invite_guest", slug)
        lifespan = request.POST.get("lifespan", "24")
        if lifespan not in {"4", "12", "24", "48", "72", "168"}:
            messages.error(request, "Choose how long the guest can use this link.")
            return redirect("invite_guest", slug)
        link = home.invites.create(
            generation=home.generation,
            digest=digest("guest", token),
            hours=int(hours),
            expires=timezone.now() + timedelta(hours=int(lifespan)),
        )
        request.session["new_invite"] = [link.pk, token]
        return redirect("invite_guest", slug)
    new = request.session.pop("new_invite", None)
    url = None
    issued = (
        home.invites.filter(pk=new[0], used=False, expires__gt=timezone.now()).first()
        if new
        else None
    )
    if issued:
        url = origin(request, "redeem", slug, new[1])
    return render(
        request,
        "invite.html",
        {
            "link": url,
            "image": qr(url) if url else None,
            "home": home,
            "issued": issued,
            "full": active(request.site).filter(home=home).count() >= request.site.capacity,
        },
    )


@scoped()
@require_POST
def revoke_guest(request, slug, pk):
    home = resident_home(request)
    if home:
        home.invites.filter(pk=pk).update(used=True)
    return redirect("resident", slug)


@scoped(demo_guest=True)
def redeem(request, slug, token):
    invite = (
        GuestLink.objects.select_related("home")
        .filter(
            home__site=request.site,
            home__suspended=False,
            digest=digest("guest", token),
            used=False,
            expires__gt=timezone.now(),
        )
        .first()
    )
    if not invite or invite.generation != invite.home.generation:
        return render(request, "expired.html", status=410)
    return booking(request, invite.home, invite=invite)


@scoped(demo_guest=True)
def receipt(request, slug):
    permit = get_object_or_404(unexpired(request.site), pk=request.session.get("receipt"))
    return render(
        request, "receipt.html", {"permit": permit, "zones": request.site.zones.filter(active=True)}
    )


@scoped(demo_guest=True)
@require_GET
def reminder(request, slug, pk):
    permit = get_object_or_404(unexpired(request.site), pk=pk)
    home = resident_home(request)
    if not (home and home.pk == permit.home_id) and request.session.get("receipt") != permit.pk:
        raise Http404

    def utc(value):
        return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")

    # Do not put a plate, address, link or access code on a potentially shared calendar.
    identifier = digest("calendar", str(permit.request_id))[:32]
    fields = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Walking Cities//Parking//EN",
        "BEGIN:VEVENT",
        f"UID:{identifier}@parking.invalid",
        f"DTSTAMP:{utc(timezone.now())}",
        f"DTSTART:{utc(permit.end)}",
        f"DTEND:{utc(permit.end + timedelta(minutes=5))}",
        "CLASS:PRIVATE",
        "TRANSP:TRANSPARENT",
        f"SUMMARY:Parking permit {permit.pk} expires",
        "DESCRIPTION:Check the resident portal for changes or cancellations.",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:-PT15M",
        "DESCRIPTION:Parking permit expires in 15 minutes",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    response = HttpResponse("\r\n".join(fields), content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="parking-expiry.ics"'
    return response
