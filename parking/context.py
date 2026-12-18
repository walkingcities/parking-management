from django.conf import settings
from django.utils import timezone


def shared(request):
    site = getattr(request, "site", None)
    role = getattr(request, "role", "")
    return {
        "site": site,
        "role": role,
        "is_manager": role == "manager",
        "now": timezone.now(),
        "is_demo": bool(site and site.demo_until),
        "allow_demo": settings.ALLOW_DEMO,
        "route": getattr(request.resolver_match, "url_name", ""),
    }
