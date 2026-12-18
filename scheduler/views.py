from datetime import date, datetime, time

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import PasswordChangeView
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BookingForm, ProfileUpdateForm, RegisterForm, ResourceForm
from .models import Booking, Resource, UserProfile

User = get_user_model()


def is_admin(user):
    """Return True for superusers and staff roles."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, 'userprofile', None) or getattr(user, 'profile', None)
    return bool(
        profile
        and profile.role in (UserProfile.Role.FACULTY_ADMIN, UserProfile.Role.AV_STAFF)
    )


def _add_form_errors(form, error_dict):
    """Attach ValidationError messages to the correct form fields."""
    for field, errors in error_dict.items():
        if field in form.fields:
            for error in errors:
                form.add_error(field, error)
        else:
            for error in errors:
                form.add_error(None, error)


def register_view(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Account created. Welcome to CampusScheduler!')
            return redirect('dashboard')
    else:
        form = RegisterForm()
    return render(request, 'scheduler/register.html', {'form': form})


def login_view(request):
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f'Welcome back, {user.username}!')
            return redirect('dashboard')
    else:
        form = AuthenticationForm(request)
    return render(request, 'scheduler/login.html', {'form': form})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('login')


@login_required
def dashboard_view(request):
    admin = is_admin(request.user)
    pending_qs = Booking.objects.filter(status=Booking.Status.PENDING).select_related(
        'resource', 'user'
    )

    if admin:
        context = {
            'is_admin': True,
            'total_bookings': Booking.objects.count(),
            'pending_bookings': pending_qs.count(),
            'active_resources': Resource.objects.filter(is_active=True).count(),
            'total_users': User.objects.count(),
            'pending_queue': pending_qs.order_by('start_time'),
            'bookings': Booking.objects.all().select_related('resource', 'user'),
        }
    else:
        my_bookings = Booking.objects.filter(user=request.user).select_related('resource')
        context = {
            'is_admin': False,
            'total_bookings': my_bookings.count(),
            'pending_bookings': my_bookings.filter(status=Booking.Status.PENDING).count(),
            'approved_bookings': my_bookings.filter(status=Booking.Status.APPROVED).count(),
            'bookings': my_bookings.order_by('-start_time'),
        }
    return render(request, 'scheduler/dashboard.html', context)


@login_required
def resources_view(request):
    resources = Resource.objects.filter(is_active=True)

    resource_type = (request.GET.get('type') or '').strip().upper()
    if resource_type in Resource.ResourceType.values:
        resources = resources.filter(resource_type=resource_type)
    else:
        resource_type = ''

    min_capacity_raw = (request.GET.get('min_capacity') or '').strip()
    min_capacity = None
    if min_capacity_raw:
        try:
            min_capacity = int(min_capacity_raw)
            resources = resources.filter(capacity__gte=min_capacity)
        except ValueError:
            min_capacity = None

    selected_date_raw = (request.GET.get('date') or '').strip()
    selected_date = None
    try:
        selected_date = date.fromisoformat(selected_date_raw) if selected_date_raw else None
    except ValueError:
        selected_date = None

    booked_by_resource = {}
    if selected_date:
        day_start = datetime.combine(selected_date, time.min)
        day_end = datetime.combine(selected_date, time.max)
        if timezone.is_naive(day_start):
            day_start = timezone.make_aware(day_start)
            day_end = timezone.make_aware(day_end)

        for booking in Booking.objects.filter(
            status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
            start_time__lt=day_end,
            end_time__gt=day_start,
        ).select_related('resource', 'user').order_by('start_time'):
            booked_by_resource.setdefault(booking.resource_id, []).append(booking)

    return render(
        request,
        'scheduler/resources.html',
        {
            'resources': resources,
            'resource_types': Resource.ResourceType.choices,
            'selected_type': resource_type,
            'min_capacity': min_capacity_raw if min_capacity is not None else '',
            'selected_date': selected_date_raw if selected_date else '',
            'booked_by_resource': booked_by_resource,
        },
    )


@login_required
def create_booking_view(request):
    initial = {}
    resource_id = (request.GET.get('resource') or '').strip()
    if resource_id.isdigit():
        initial['resource'] = int(resource_id)

    if request.method == 'POST':
        form = BookingForm(request.POST)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.user = request.user
            booking.status = Booking.Status.PENDING
            try:
                with transaction.atomic():
                    # Lock the resource row so concurrent booking requests for the same
                    # resource are serialized (effective on PostgreSQL/production DBs;
                    # compatible with SQLite locally, though SQLite locking is coarser).
                    locked_resource = Resource.objects.select_for_update().get(
                        pk=booking.resource_id
                    )
                    booking.resource = locked_resource
                    booking.full_clean()
                    booking.save()
                messages.success(request, 'Booking request submitted for approval.')
                return redirect('dashboard')
            except ValidationError as exc:
                _add_form_errors(form, exc.error_dict)
    else:
        form = BookingForm(initial=initial)

    return render(request, 'scheduler/booking_form.html', {'form': form})


@login_required
def resource_bookings_api(request, resource_id):
    """Return upcoming pending/approved bookings for a resource as JSON."""
    if not Resource.objects.filter(pk=resource_id).exists():
        return JsonResponse({'error': 'Resource not found.'}, status=404)

    now = timezone.now()
    bookings = (
        Booking.objects.filter(
            resource_id=resource_id,
            status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
            end_time__gt=now,
        )
        .order_by('start_time')
    )

    def _fmt_window(start, end):
        start_local = timezone.localtime(start)
        end_local = timezone.localtime(end)
        # Format: dd Mon, hh:mm AM - hh:mm PM (include end date if different day)
        start_str = start_local.strftime('%d %b, %I:%M %p')
        if start_local.date() == end_local.date():
            end_str = end_local.strftime('%I:%M %p')
        else:
            end_str = end_local.strftime('%d %b, %I:%M %p')
        return f'{start_str} – {end_str}'

    return JsonResponse(
        {
            'resource_id': resource_id,
            'bookings': [
                {
                    'id': booking.pk,
                    'title': booking.title,
                    'status': booking.status,
                    'status_display': booking.get_status_display(),
                    'start_iso': booking.start_time.isoformat(),
                    'end_iso': booking.end_time.isoformat(),
                    'window': _fmt_window(booking.start_time, booking.end_time),
                }
                for booking in bookings
            ],
        }
    )


@login_required
@require_POST
def cancel_booking_view(request, pk):
    booking = get_object_or_404(Booking.objects.select_related('resource'), pk=pk)
    allowed = False
    if is_admin(request.user):
        allowed = True
    elif booking.user_id == request.user.pk:
        allowed = (
            booking.status == Booking.Status.PENDING
            and booking.start_time > timezone.now()
        )

    if allowed:
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=['status'])
        messages.success(request, f'Booking "{booking.title}" was cancelled.')
    else:
        messages.error(
            request,
            'You cannot cancel this booking. Only pending future bookings can be '
            'cancelled by their owner.',
        )
    return redirect('dashboard')


@login_required
def profile_view(request):
    user = request.user
    profile = getattr(user, 'userprofile', None) or getattr(user, 'profile', None)
    admin = is_admin(user)
    now = timezone.now()

    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, instance=user, profile=profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile details have been updated.')
            return redirect('profile')
    else:
        form = ProfileUpdateForm(instance=user, profile=profile)

    if admin:
        role_scope = 'Campus-wide approvals & resources'
        summary_stats = [
            {
                'label': 'Pending Reviews',
                'value': Booking.objects.filter(
                    status=Booking.Status.PENDING
                ).count(),
                'meta': 'Requests awaiting review',
            },
            {
                'label': 'Approved Bookings',
                'value': Booking.objects.filter(
                    status=Booking.Status.APPROVED
                ).count(),
                'meta': 'Confirmed across campus',
            },
            {
                'label': 'Active Resources',
                'value': Resource.objects.filter(is_active=True).count(),
                'meta': 'Available to book',
            },
            {
                'label': 'Total Requests',
                'value': Booking.objects.count(),
                'meta': 'All-time submissions',
            },
        ]
    else:
        role_scope = ''
        my_bookings = Booking.objects.filter(user=user)
        summary_stats = [
            {
                'label': 'Total Bookings',
                'value': my_bookings.count(),
                'meta': 'All your requests',
            },
            {
                'label': 'Approved',
                'value': my_bookings.filter(
                    status=Booking.Status.APPROVED
                ).count(),
                'meta': 'Confirmed bookings',
            },
            {
                'label': 'Pending',
                'value': my_bookings.filter(
                    status=Booking.Status.PENDING
                ).count(),
                'meta': 'Awaiting review',
            },
            {
                'label': 'Upcoming',
                'value': my_bookings.filter(
                    status=Booking.Status.APPROVED,
                    start_time__gte=now,
                ).count(),
                'meta': 'Approved & scheduled',
            },
        ]

    return render(
        request,
        'scheduler/profile.html',
        {
            'profile': profile,
            'form': form,
            'is_admin': admin,
            'role_scope': role_scope,
            'summary_stats': summary_stats,
        },
    )


class ProfilePasswordChangeView(PasswordChangeView):
    """Django's built-in password-change flow, restyled for CampusScheduler."""

    template_name = 'scheduler/password_change.html'
    success_url = reverse_lazy('profile')

    def form_valid(self, form):
        messages.success(self.request, 'Your password has been changed successfully.')
        return super().form_valid(form)


def _require_admin(request):
    if not is_admin(request.user):
        return HttpResponseForbidden('You do not have permission to manage this resource.')
    return None


@login_required
def manage_bookings_view(request):
    forbidden = _require_admin(request)
    if forbidden:
        return forbidden

    status_filter = (request.GET.get('status') or 'ALL').strip().upper()
    valid_filters = ['ALL'] + Booking.Status.values
    if status_filter not in valid_filters:
        status_filter = 'ALL'

    bookings = Booking.objects.all().select_related('resource', 'user')
    if status_filter != 'ALL':
        bookings = bookings.filter(status=status_filter)

    return render(
        request,
        'scheduler/manage_bookings.html',
        {
            'bookings': bookings.order_by('start_time'),
            'status_filters': valid_filters,
            'status_filter': status_filter,
            'status_choices': Booking.Status.choices,
        },
    )


@login_required
@require_POST
def update_booking_status_view(request, pk):
    forbidden = _require_admin(request)
    if forbidden:
        return forbidden

    booking = get_object_or_404(Booking, pk=pk)
    new_status = (request.POST.get('status') or '').strip().upper()
    if new_status not in (Booking.Status.APPROVED, Booking.Status.REJECTED):
        messages.error(request, 'Invalid status update.')
    else:
        booking.status = new_status
        booking.save(update_fields=['status'])
        messages.success(request, f'Booking "{booking.title}" marked {new_status.lower()}.')
    return redirect('manage_bookings')


@login_required
def manage_resources_view(request):
    forbidden = _require_admin(request)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add':
            form = ResourceForm(request.POST)
            if form.is_valid():
                resource = form.save()
                messages.success(request, f'Resource "{resource.name}" added.')
                return redirect('manage_resources')
        elif action == 'toggle':
            resource = get_object_or_404(Resource, pk=request.POST.get('resource_id'))
            resource.is_active = not resource.is_active
            resource.save(update_fields=['is_active'])
            state = 'active' if resource.is_active else 'inactive'
            messages.success(request, f'Resource "{resource.name}" is now {state}.')
            return redirect('manage_resources')
        else:
            messages.error(request, 'Invalid resource action.')
    else:
        form = ResourceForm()

    return render(
        request,
        'scheduler/manage_resources.html',
        {'form': form, 'resources': Resource.objects.all().order_by('name')},
    )
