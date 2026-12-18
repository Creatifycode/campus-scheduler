from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def is_admin(user):
    """Template-friendly equivalent of scheduler.views.is_admin."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, 'profile', None) or getattr(user, 'userprofile', None)
    return bool(
        profile
        and profile.role in ('FACULTY_ADMIN', 'AV_STAFF')
    )


@register.filter
def is_future(value):
    """Return True when a datetime is still in the future."""
    if not value:
        return False
    return value > timezone.now()


@register.filter
def get_item(mapping, key):
    """Look up a dictionary key, returning an empty list when missing."""
    if not mapping:
        return []
    return mapping.get(key, [])


@register.filter
def status_class(value):
    """Map a booking status to its CSS modifier class."""
    return {
        'PENDING': 'status-pending',
        'APPROVED': 'status-approved',
        'REJECTED': 'status-rejected',
        'CANCELLED': 'status-cancelled',
    }.get(value, 'status-cancelled')
