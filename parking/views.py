import secrets
from datetime import timedelta
from hmac import compare_digest

import pyotp
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .access import remote, sites, staff, store_cards
from .forms import Claim, SignIn
from .models import Check, Incident, Membership, Permit, Property, StaffProfile
from .services import add_homes, limited, log, qr, refund_attempt, save_zones


def csrf_error(request, reason=""):
    return render(request, "403.html", status=403)


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM parking_property LIMIT 1")
    return HttpResponse("ok", content_type="text/plain")


def claimed():
    return User.objects.filter(is_staff=True).exists()


def index(request):
    if request.user.is_authenticated:
        return redirect("console")
    if not claimed():
        return render(request, "start.html")
    active = list(sites().filter(demo_until=None)[:2])
    if len(active) == 1:
        return redirect("resident", active[0].slug)
    return render(request, "welcome.html")


def create_user(data, operator=False):
    email = data["email"].lower()
    user = User.objects.create_user(
        username=email,
        email=email,
        first_name=data["name"],
        password=data["password"],
        is_staff=operator,
    )
    StaffProfile.objects.create(user=user)
    return user


@sensitive_post_parameters()
def claim(request):
    if claimed():
        return redirect("login")
    form = Claim(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if limited("setup", remote(request), 10):
            form.add_error(None, "Too many tries. Wait ten minutes and try again.")
        elif form.is_valid():
            expected = settings.SETUP_CODE
            if len(expected) < 12 or not compare_digest(
                form.cleaned_data["setup"].encode(), expected.encode()
            ):
                form.add_error(
                    "setup",
                    "Check the setup code from your host. It must have at least 12 characters.",
                )
            else:
                with transaction.atomic():
                    if claimed():
                        return redirect("login")
                    user = create_user(form.cleaned_data, operator=True)
                login(request, user)
                return redirect("setup", 1)
    return render(
        request,
        "auth.html",
        {
            "form": form,
            "title": "Create your manager account",
            "cta": "Continue to property setup",
            "note": "You’ll use this account to manage properties, invite staff and recover household access.",
        },
    )


def verified_step(secret, value):
    """Use one instant to validate and consume a time-based code, including at rollover."""
    now = timezone.now()
    totp = pyotp.TOTP(secret)
    if len(value) == 6 and value.isascii() and value.isdigit() and totp.verify(value, for_time=now):
        return totp.timecode(now)
    return None


def correct_otp(profile, value):
    if not profile.totp_secret:
        return True
    step = verified_step(profile.totp_secret, value)
    if step is None:
        return False
    return (
        StaffProfile.objects.filter(
            pk=profile.pk, totp_secret=profile.totp_secret, last_otp_step__lt=step
        ).update(last_otp_step=step)
        == 1
    )


@sensitive_post_parameters()
def signin(request):
    form = SignIn(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        email = data["email"].lower()
        if limited("login", email) or limited("login-network", remote(request), 100):
            form.add_error(None, "Too many tries. Wait ten minutes before signing in again.")
        else:
            user = authenticate(request, username=email, password=data["password"])
            if user and hasattr(user, "parking") and correct_otp(user.parking, data["otp"]):
                refund_attempt("login", email)
                refund_attempt("login-network", remote(request))
                login(request, user)
                dest = request.GET.get("next", "")
                return redirect(
                    dest
                    if dest.startswith("/")
                    and url_has_allowed_host_and_scheme(
                        dest, {request.get_host()}, require_https=request.is_secure()
                    )
                    else "console"
                )
            form.add_error(
                None, "Check your email, password and authenticator code, then try again."
            )
    return render(
        request,
        "auth.html",
        {
            "form": form,
            "title": "Staff sign in",
            "cta": "Sign in",
            "note": "For property teams, board members and patrol agents.",
        },
    )


@require_POST
def signout(request):
    logout(request)
    return redirect("index")


@staff
def console(request):
    memberships = list(request.user.memberships.select_related("site").filter(site__in=sites()))
    if len(memberships) == 1 and "all" not in request.GET:
        m = memberships[0]
        return redirect(
            {"patrol": "patrol", "manager": "dashboard", "board": "reports"}[m.role], m.site.slug
        )
    if not memberships and request.user.is_staff:
        return redirect("setup", 1)
    return render(request, "console.html", {"memberships": memberships})


@transaction.atomic
def refresh_signin(request, password, profile, action):
    # A fresh password hash invalidates other sessions using Django's standard session check.
    profile.save(update_fields=["totp_secret", "last_otp_step"])
    user = request.user
    user.set_password(password)
    user.save(update_fields=["password"])
    update_session_auth_hash(request, user)
    request.session.pop("newotp", None)
    for membership in user.memberships.select_related("site"):
        log(membership.site, user, action)


@staff
@sensitive_post_parameters()
def security(request):
    user = request.user
    profile = user.parking
    if profile.demo_until:
        raise PermissionDenied
    key = request.session.get("newotp")
    if not key and not profile.totp_secret:
        key = pyotp.random_base32()
        request.session["newotp"] = key
    if request.method == "POST":
        otp = request.POST.get("otp", "").strip()
        password = request.POST.get("password", "")
        if (
            limited("security", user.username)
            or len(password) > 256
            or not user.check_password(password)
        ):
            messages.error(
                request, "Check your password or wait ten minutes if you’ve tried too often."
            )
        elif profile.totp_secret and correct_otp(profile, otp):
            profile.totp_secret = ""
            profile.last_otp_step = -1
            refresh_signin(request, password, profile, "Two-step disabled")
            messages.success(
                request, "Two-step sign-in is off. Other sessions have been signed out."
            )
            return redirect("console")
        elif key and not profile.totp_secret and (step := verified_step(key, otp)) is not None:
            profile.totp_secret = key
            profile.last_otp_step = step
            refresh_signin(request, password, profile, "Two-step enabled")
            request.session.pop("newotp", None)
            messages.success(
                request,
                "Two-step sign-in enabled. Other sessions have been signed out. Wait for a fresh code to sign in again.",
            )
            return redirect("console")
        else:
            messages.error(request, "Check the six-digit code and try again.")
    image = (
        qr(pyotp.TOTP(key).provisioning_uri(name=user.email, issuer_name="Walking Cities Parking"))
        if key
        else ""
    )
    return render(request, "security.html", {"image": image, "key": key})


@require_POST
@transaction.atomic
def demo(request):
    if not settings.ALLOW_DEMO or request.user.is_authenticated:
        raise PermissionDenied
    if limited("demo", remote(request), 20, 60):
        return HttpResponse("Demo limit reached. Please try again later.", status=429)
    now = timezone.now()
    expires = now + timedelta(hours=2)
    user = User.objects.create_user(
        username=f"preview-{secrets.token_hex(10)}", first_name="Alex", password=None
    )
    StaffProfile.objects.create(user=user, demo_until=expires)
    site = Property.objects.create(
        name="Willow Court",
        kind="condo",
        tz="America/Los_Angeles",
        contact="Front desk · help@example.org",
        region="CA",
        max_hours=168,
        guest_hours=24,
        patrol_days=list(range(7)),
        demo_until=expires,
        rules="Use marked stalls only. Keep driveways clear. A permit doesn’t reserve a space.",
    )
    Property.objects.filter(pk=site.pk).update(created=now - timedelta(days=28))
    Membership.objects.create(user=user, site=site, role="manager")
    save_zones(site, [("Courtyard", None), ("North row", 24), ("Garden gate", 4)])
    cards = add_homes(site, [f"Home {i}" for i in range(101, 113)], "Example")
    zone = site.zones.first()
    for i, home in enumerate(site.homes.all()[1:8]):
        permit = Permit.objects.create(
            home=home,
            plate=f"SAMPLE{i}",
            region="CA",
            start=now - timedelta(hours=4),
            end=now + timedelta(hours=i + 1),
            issued=now - timedelta(hours=4),
        )
        Check.objects.create(
            agent=user,
            zone=zone,
            plate=permit.plate,
            region="CA",
            status="valid",
            permit=permit,
            observed=now - timedelta(minutes=i + 12),
        )
    for i in range(3):
        check = Check.objects.create(
            agent=user,
            zone=zone,
            plate="DEMO42",
            region="CA",
            status="missing",
            observed=now - timedelta(days=i, minutes=4),
        )
        Incident.objects.create(
            observation=check,
            reason="permit",
            delivered=True,
            notes="Example warning for a vehicle in the courtyard.",
            due_review=i == 0,
        )
    log(site, "Example", "Sample property created", "Fictional data · expires in two hours")
    login(request, user)
    request.session.set_expiry(7200)
    store_cards(request, site, cards)
    return redirect("dashboard", site.slug)
