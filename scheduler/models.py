from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):
    class Role(models.TextChoices):
        STUDENT_LEAD = 'STUDENT_LEAD', 'Student Lead'
        FACULTY_ADMIN = 'FACULTY_ADMIN', 'Faculty Admin'
        AV_STAFF = 'AV_STAFF', 'AV Staff'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT_LEAD,
    )
    club_name = models.CharField(max_length=120, blank=True)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class Resource(models.Model):
    class ResourceType(models.TextChoices):
        ROOM = 'ROOM', 'Room'
        EQUIPMENT = 'EQUIPMENT', 'Equipment'

    name = models.CharField(max_length=120, unique=True)
    resource_type = models.CharField(max_length=20, choices=ResourceType.choices)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.get_resource_type_display()})"


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        CANCELLED = 'CANCELLED', 'Cancelled'

    resource = models.ForeignKey(
        Resource,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    title = models.CharField(max_length=150)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-start_time', '-created_at']

    def __str__(self):
        return f"{self.title} - {self.resource.name} ({self.status})"

    def clean(self):
        errors = {}

        if self.start_time and self.end_time:
            if self.start_time >= self.end_time:
                errors['end_time'] = 'End time must be after start time.'

            # Enforce advance booking limit: no more than 14 days in the future.
            max_advance = timezone.now() + timedelta(days=14)
            if self.start_time > max_advance:
                errors['start_time'] = (
                    'Bookings can only be made up to 14 days in advance.'
                )

        # Ensure the resource is active (only when a resource is set).
        if self.resource_id and not Resource.objects.filter(
            pk=self.resource_id, is_active=True
        ).exists():
            errors['resource'] = 'This resource is not active and cannot be booked.'

        # Overlap check for PENDING/APPROVED bookings on the same resource.
        if (
            self.resource_id
            and self.start_time
            and self.end_time
            and not errors.get('start_time')
            and not errors.get('end_time')
        ):
            conflicts = Booking.objects.filter(
                resource_id=self.resource_id,
                status__in=[self.Status.PENDING, self.Status.APPROVED],
                start_time__lt=self.end_time,
                end_time__gt=self.start_time,
            )
            if self.pk:
                conflicts = conflicts.exclude(pk=self.pk)

            conflict = conflicts.order_by('start_time').first()
            if conflict:
                # Show the conflicting window in a clear, local-time-friendly format.
                start_display = timezone.localtime(conflict.start_time).strftime('%Y-%m-%d %H:%M')
                end_display = timezone.localtime(conflict.end_time).strftime('%Y-%m-%d %H:%M')
                errors['start_time'] = (
                    f'This time conflicts with an existing {conflict.get_status_display().lower()} '
                    f'booking ({start_display} to {end_display}).'
                )

        if errors:
            raise ValidationError(errors)
