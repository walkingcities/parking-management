import secrets
from datetime import timedelta

from django.contrib.auth import login
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .access import origin, scoped
from .forms import MemberForm, Signup
from .models import Membership, StaffInvite
from .services import digest, log
from .views import create_user


@scoped("manager")
def team(request, slug):
    site = request.site
    form = MemberForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if site.demo_until:
            raise PermissionDenied
        email = form.cleaned_data["email"].lower()
        if site.memberships.filter(user__username=email).exists():
            form.add_error("email", "This person already has access.")
        else:
            token = secrets.token_urlsafe(32)
            with transaction.atomic():
                site.staff_invites.filter(email=email).update(used=True)
                site.staff_invites.create(
                    email=email,
                    digest=digest("staff", token),
                    role=form.cleaned_data["role"],
                    expires=timezone.now() + timedelta(days=2),
                )
                log(
                    site,
                    request.user,
                    "Staff invitation created",
                    f"{email} · {form.cleaned_data['role']}",
                )
            request.session["team_link"] = [site.pk, token]
            return redirect("team", slug)
    link = request.session.pop("team_link", None)
    return render(
        request,
        "team.html",
        {
            "form": form,
            "members": site.memberships.select_related("user"),
            "invites": site.staff_invites.filter(used=False, expires__gt=timezone.now()),
            "link": origin(request, "join", link[1]) if link and link[0] == site.pk else None,
        },
    )


@scoped("manager")
@require_POST
@transaction.atomic
def remove(request, slug, kind, pk):
    site = request.site
    if kind == "member":
        member = site.memberships.filter(pk=pk).exclude(user=request.user).first()
        if member:
            log(site, request.user, "Staff access removed", str(member.user))
            site.staff_invites.filter(email=member.user.email).update(used=True)
            member.delete()
    elif kind == "invite":
        site.staff_invites.filter(pk=pk).update(used=True)
        log(site, request.user, "Staff invitation revoked", str(pk))
    return redirect("team", slug)


@sensitive_post_parameters()
def join(request, token):
    invite = StaffInvite.objects.filter(
        digest=digest("staff", token), used=False, expires__gt=timezone.now()
    ).first()
    if not invite:
        return render(request, "expired.html", status=410)
    exists = User.objects.filter(username=invite.email).exists()
    matches = request.user.is_authenticated and request.user.username == invite.email
    if request.user.is_authenticated and not matches:
        return render(request, "join.html", {"invitation": invite, "mismatch": True})
    if exists and not matches:
        return render(request, "join.html", {"invitation": invite, "signin": True})
    form = None if matches else Signup(request.POST or None, initial={"email": invite.email})
    if form:
        form.fields["email"].disabled = True
    if request.method == "POST" and (matches or form.is_valid()):
        with transaction.atomic():
            if not StaffInvite.objects.filter(
                pk=invite.pk, used=False, expires__gt=timezone.now()
            ).update(used=True):
                return render(request, "expired.html", status=410)
            user = request.user if matches else create_user(form.cleaned_data)
            Membership.objects.get_or_create(
                user=user, site=invite.site, defaults={"role": invite.role}
            )
            log(invite.site, user, "Staff invitation accepted", invite.get_role_display())
        if not matches:
            login(request, user)
        return redirect("console")
    return render(request, "join.html", {"invitation": invite, "form": form})
