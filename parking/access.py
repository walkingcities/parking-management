from functools import wraps

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from .models import Membership, Property


def remote(request):
    # Only use an explicitly trusted, sanitizing proxy. No user-controlled IP headers by default.
    return request.META.get("REMOTE_ADDR") or "local"


def origin(request, route, *args):
    path = reverse(route, args=args)
    return settings.PUBLIC_URL + path if settings.PUBLIC_URL else request.build_absolute_uri(path)


def sites():
    return Property.objects.filter(Q(demo_until__isnull=True) | Q(demo_until__gt=timezone.now()))


def staff(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_authenticated:
            profile = getattr(request.user, "parking", None)
            if profile and (not profile.demo_until or profile.demo_until > timezone.now()):
                return view(request, *args, **kwargs)
            logout(request)
        return redirect_to_login(request.get_full_path())

    return wrapped


def scoped(*roles, demo_guest=False):
    def decorator(view):
        @wraps(view)
        def wrapped(request, slug, *args, **kwargs):
            site = get_object_or_404(sites(), slug=slug)
            if (
                site.demo_until
                and not (demo_guest and not roles)
                and (
                    not request.user.is_authenticated
                    or not site.memberships.filter(user=request.user).exists()
                )
            ):
                raise Http404
            request.site = site
            request.role = ""
            if roles:
                member = get_object_or_404(Membership, site=site, user=request.user)
                if member.role not in roles:
                    raise PermissionDenied
                request.role = member.role
            with timezone.override(site.zoneinfo):
                return view(request, slug, *args, **kwargs)

        return staff(wrapped) if roles else wrapped

    return decorator


def resident_home(request):
    key = request.session.get("home", {})
    if key.get("site") != request.site.pk or key.get("until", 0) < timezone.now().timestamp():
        return None
    return request.site.homes.filter(
        pk=key.get("pk"), generation=key.get("generation"), suspended=False
    ).first()


def allow_household(request, home):
    request.session.cycle_key()
    request.session["home"] = {
        "site": home.site_id,
        "pk": home.pk,
        "generation": home.generation,
        "until": int(timezone.now().timestamp()) + 60 * 60 * 4,
    }


def store_cards(request, site, cards):
    request.session["cards"] = {
        "site": site.pk,
        "rows": cards,
        "until": int(timezone.now().timestamp()) + 1800,
    }


def current_cards(request):
    packet = request.session.get("cards", {})
    if packet.get("until", 0) < timezone.now().timestamp():
        request.session.pop("cards", None)
        return []
    if packet.get("site") == request.site.pk:
        return packet.get("rows", [])
    return []
