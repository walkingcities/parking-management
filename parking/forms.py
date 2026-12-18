import csv
import io
import uuid
from urllib.parse import urlsplit
from zoneinfo import available_timezones

from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import Incident, Membership, ShiftReview, Zone
from .services import normalize, sanitize_image

TEMPLATES = {
    "hoa": ("Homeowners association", "One shared permit per home", 1, 720, 24, 3),
    "condo": ("Condominiums", "Two permits with short guest stays", 2, 168, 12, 3),
    "apartments": ("Apartments", "Long-term residents and overnight guests", 2, 8760, 48, 4),
    "other": ("Other property", "Start with a simple day pass", 1, 24, 8, 2),
}
ZONES = sorted(z for z in available_timezones() if not z.startswith(("posix/", "right/", "Etc/")))


def email_field():
    return forms.EmailField(
        label="Work email",
        max_length=150,
        widget=forms.EmailInput(attrs={"autocomplete": "username"}),
    )


class Signup(forms.Form):
    name = forms.CharField(
        label="Your name", max_length=80, widget=forms.TextInput(attrs={"autocomplete": "name"})
    )
    email = email_field()
    password = forms.CharField(
        strip=False,
        max_length=256,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Use at least 12 characters and a unique password.",
    )

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(username=email).exists():
            raise ValidationError("This email has a staff account. Sign in instead.")
        return email

    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(
            password,
            User(
                username=self.cleaned_data.get("email", ""),
                first_name=self.cleaned_data.get("name", ""),
            ),
        )
        return password


class Claim(Signup):
    setup = forms.CharField(
        label="Setup code",
        max_length=256,
        help_text="Use the private code from your hosting settings or startup screen.",
        widget=forms.PasswordInput(attrs={"autocomplete": "off"}),
    )
    field_order = ["setup", "name", "email", "password"]


class SignIn(forms.Form):
    email = email_field()
    password = forms.CharField(
        strip=False,
        max_length=256,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    otp = forms.CharField(
        label="Authenticator code",
        required=False,
        max_length=6,
        help_text="Only if you enabled two-step sign-in.",
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}),
    )


class ProfileForm(forms.Form):
    kind = forms.ChoiceField(
        label="Property type", choices=[(k, v[0]) for k, v in TEMPLATES.items()]
    )
    name = forms.CharField(
        label="Property name",
        max_length=70,
        widget=forms.TextInput(attrs={"placeholder": "Example Gardens"}),
    )
    tz = forms.ChoiceField(
        label="Time zone", choices=[(z, z.replace("_", " ")) for z in ZONES], initial="UTC"
    )
    region = forms.CharField(
        label="Usual plate region",
        max_length=12,
        required=False,
        help_text="State, province or country. Residents can change it.",
        widget=forms.TextInput(attrs={"placeholder": "e.g. CA"}),
    )
    contact = forms.CharField(
        label="Parking help contact",
        max_length=140,
        help_text="Use a public office phone or email. This appears on signs and the resident page.",
    )

    map_url = forms.URLField(
        label="Public parking map link (optional)",
        required=False,
        max_length=500,
        assume_scheme="https",
        help_text="Use a public HTTPS link your community approves. Leave out names and private access codes.",
    )

    def clean_map_url(self):
        url = self.cleaned_data["map_url"]
        if url:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or parsed.username is not None:
                raise ValidationError("Use a public HTTPS address without sign-in details.")
        return url

    def clean_region(self):
        value = normalize(self.cleaned_data["region"])
        if len(value) > 12:
            raise ValidationError("Use a shorter region code.")
        return value


class PolicyForm(forms.Form):
    capacity = forms.IntegerField(label="Active vehicles per home", min_value=1, max_value=100)
    max_hours = forms.IntegerField(
        label="Longest permit in hours",
        min_value=1,
        max_value=8760,
        help_text="24 = 1 day · 168 = 1 week · 8,760 = 1 year",
    )
    guest_hours = forms.IntegerField(
        label="Guest invitation limit in hours", min_value=1, max_value=8760
    )
    threshold = forms.IntegerField(label="Send for review at incident", min_value=1, max_value=99)
    months = forms.IntegerField(label="Look back this many months", min_value=1, max_value=120)
    shift_hour = forms.TypedChoiceField(
        label="Patrol day starts at",
        choices=[(i, f"{i:02}:00") for i in range(24)],
        coerce=int,
        initial=18,
    )
    patrol_days = forms.TypedMultipleChoiceField(
        label="Which patrol days should you compare?",
        choices=list(enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])),
        coerce=int,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    areas = forms.CharField(
        label="Parking areas",
        max_length=2600,
        widget=forms.Textarea(attrs={"rows": 3}),
        initial="General parking",
        help_text="One name per line. For a time limit, add a comma and hours. Example: Visitor row, 24",
    )
    rules = forms.CharField(
        label="Additional parking instructions",
        max_length=3000,
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Where to park, quiet hours, accessible parking or who to call…",
            }
        ),
    )

    def clean_areas(self):
        rows, seen = [], set()
        for n, row in enumerate(self.cleaned_data["areas"].splitlines(), 1):
            if not row.strip():
                continue
            name, sep, hours = row.partition(",")
            name, hours = name.strip(), hours.strip()
            if not name or len(name) > 60 or name.casefold() in seen:
                raise ValidationError(f"Line {n} needs a unique name up to 60 characters.")
            if sep and (not hours.isdecimal() or not 1 <= int(hours) <= 8760):
                raise ValidationError(
                    f"Line {n} needs a whole number of hours between 1 and 8,760."
                )
            rows.append((name, int(hours) if sep else None))
            seen.add(name.casefold())
        if not 1 <= len(rows) <= 40:
            raise ValidationError("Add 1 to 40 parking areas.")
        return rows

    def clean(self):
        data = super().clean()
        if data.get("guest_hours", 0) > data.get("max_hours", 8760):
            self.add_error(
                "guest_hours", "Guests cannot stay longer than the maximum permit length."
            )
        return data


class RosterForm(forms.Form):
    labels = forms.CharField(
        label="Paste a list",
        required=False,
        max_length=250000,
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": "Unit 101\nUnit 102\nUnit 103"}),
    )
    upload = forms.FileField(
        label="Or upload a CSV file",
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )
    column = forms.CharField(
        label="CSV column name",
        required=False,
        max_length=80,
        help_text="Optional. We recognize unit, home, address, household, apartment, suite and lot.",
    )

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        raw, upload = data["labels"], data["upload"]
        if bool(raw) == bool(upload):
            raise ValidationError("Paste a list or choose a CSV file. Use just one source.")
        if upload:
            if upload.size > 1024 * 1024:
                raise ValidationError("Please split files larger than 1 MB into smaller lists.")
            try:
                raw = upload.read().decode("utf-8-sig")
            except UnicodeError as exc:
                raise ValidationError("Save the CSV as UTF-8, then try again.") from exc
        try:
            rows = list(csv.reader(io.StringIO(raw, newline=""), strict=True))
        except csv.Error as exc:
            raise ValidationError("Check the quotes and commas in the CSV.") from exc
        if not rows:
            raise ValidationError("Add at least one household.")
        header = [s.strip().casefold() for s in rows[0]]
        names = (
            [data["column"].casefold()]
            if data["column"]
            else [
                "unit",
                "home",
                "address",
                "household",
                "apartment",
                "suite",
                "lot",
                "unit number",
                "unit name",
                "label",
            ]
        )
        matches = [i for i, item in enumerate(header) if item in names]
        if len(matches) > 1 or (not matches and (data["column"] or (upload and len(header) > 1))):
            raise ValidationError(
                "Specify one unique column heading above so we know which field identifies each home."
            )
        column = matches[0] if matches else 0
        seen, errors, labels, duplicates = set(), [], [], []
        for n, row in enumerate(rows, 1):
            if (n == 1 and matches) or not row or (len(row) == 1 and not row[0].strip()):
                continue
            if not matches and not upload:
                label = ",".join(row)
            else:
                if len(row) != len(header):
                    errors.append(f"Row {n} has the wrong number of columns.")
                    continue
                label = row[column]
            label = " ".join(label.split())
            if not label or len(label) > 80 or not label.isprintable():
                errors.append(f"Row {n} needs a unit name with 1–80 printable characters.")
            elif label.casefold() in seen:
                duplicates.append(n)
            else:
                labels.append(label)
                seen.add(label.casefold())
        if errors:
            raise ValidationError(errors[:10])
        if not 1 <= len(labels) <= 2500:
            raise ValidationError("Add between 1 and 2,500 different households per import.")
        data.update(units=labels, duplicates=duplicates)
        return data


class VehicleForm(forms.Form):
    plate = forms.CharField(
        label="License plate",
        max_length=24,
        widget=forms.TextInput(
            attrs={
                "placeholder": "ABC 1234",
                "autocapitalize": "characters",
                "autocomplete": "off",
                "spellcheck": "false",
            }
        ),
    )
    region = forms.CharField(
        label="Issuing state, province or country",
        max_length=12,
        widget=forms.TextInput(
            attrs={"placeholder": "e.g. CA", "autocapitalize": "characters", "autocomplete": "off"}
        ),
    )

    def clean_plate(self):
        value = normalize(self.cleaned_data["plate"])
        if not 1 <= len(value) <= 18:
            raise ValidationError("Enter a plate with 1 to 18 letters or numbers.")
        return value

    def clean_region(self):
        value = normalize(self.cleaned_data["region"])
        if not 1 <= len(value) <= 12:
            raise ValidationError("Enter the region shown on the plate.")
        return value


class PermitForm(VehicleForm):
    hours = forms.IntegerField(label="Stay in hours", min_value=1, max_value=8760)
    start = forms.DateTimeField(
        label="Start later",
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )
    request_id = forms.UUIDField(initial=uuid.uuid4, widget=forms.HiddenInput())
    confirm = forms.BooleanField(label="I understand the parking rules for this property.")

    def __init__(self, *args, maximum, switch=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hours"].max_value = maximum
        self.fields["hours"].widget.attrs["max"] = maximum
        self.fields["hours"].help_text = f"Up to {maximum:,} hours."
        if switch:
            del self.fields["start"]
            self.fields[
                "confirm"
            ].label = "End the current permit immediately and switch to this vehicle."
        else:
            self.fields[
                "start"
            ].help_text = "Leave empty to start now. Use the property's local time."


class CheckForm(VehicleForm):
    request_id = forms.UUIDField(initial=uuid.uuid4, widget=forms.HiddenInput())
    zone = forms.ModelChoiceField(
        label="Parking area", queryset=Zone.objects.none(), empty_label=None
    )
    reason = forms.ChoiceField(label="Reason", choices=Incident.REASONS)
    slip = forms.CharField(label="Warning number (optional)", max_length=40, required=False)
    image = forms.FileField(
        label="Evidence photo",
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/*", "capture": "environment"}),
    )
    delivered = forms.BooleanField(label="A physical warning was delivered", required=False)
    notes = forms.CharField(
        label="What did you observe?", max_length=1200, widget=forms.Textarea(attrs={"rows": 3})
    )
    verified = forms.BooleanField(
        label="I verified the plate, location and applicable rule in person."
    )

    def __init__(self, *args, site, mode, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["zone"].queryset = site.zones.filter(active=True)
        if mode != "incident":
            for field in ("reason", "slip", "image", "delivered", "notes", "verified"):
                del self.fields[field]
        if mode == "empty":
            del self.fields["plate"], self.fields["region"]

    def clean_image(self):
        return sanitize_image(self.cleaned_data["image"])


class MemberForm(forms.Form):
    email = email_field()
    role = forms.ChoiceField(label="Role", choices=Membership.ROLES, initial="patrol")


class ShiftReviewForm(forms.Form):
    outcome = forms.ChoiceField(choices=ShiftReview.OUTCOMES, label="Review status")
    note = forms.CharField(
        label="Private manager note", max_length=800, widget=forms.Textarea(attrs={"rows": 3})
    )
    request_id = forms.UUIDField(initial=uuid.uuid4, widget=forms.HiddenInput())
