from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def duration(hours):
    if not hours:
        return "No zone limit"
    if hours % 24 == 0:
        return f"{hours // 24} day" + ("s" if hours != 24 else "")
    return f"{hours} hour" + ("s" if hours != 1 else "")


@register.filter
def when(value):
    if not value:
        return ""
    return timezone.localtime(value).strftime("%b %d, %Y · %I:%M %p %Z").replace("· 0", "· ")
