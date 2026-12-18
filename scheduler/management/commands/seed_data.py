from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from scheduler.models import Booking, Resource, UserProfile

User = get_user_model()


class Command(BaseCommand):
    help = 'Seed the database with demo users, resources, and bookings (idempotent).'

    def handle(self, *args, **options):
        with transaction.atomic():
            users = self._seed_users()
            resources = self._seed_resources()
            bookings = self._seed_bookings(users, resources)

        self.stdout.write(self.style.SUCCESS('Seed data applied successfully.'))
        self.stdout.write(f'Users ready: {", ".join(users.keys())}')
        self.stdout.write(f'Resources ready: {len(resources)}')
        self.stdout.write(f'Bookings ready: {len(bookings)}')
        self.stdout.write('Demo password for newly created users: demo1234')

    def _seed_users(self):
        """Create demo users and ensure their profiles/roles are set."""
        specs = [
            {
                'username': 'faculty_admin',
                'email': 'faculty_admin@example.com',
                'role': UserProfile.Role.FACULTY_ADMIN,
                'club_name': '',
            },
            {
                'username': 'av_staff',
                'email': 'av_staff@example.com',
                'role': UserProfile.Role.AV_STAFF,
                'club_name': '',
            },
            {
                'username': 'priya',
                'email': 'priya@example.com',
                'role': UserProfile.Role.STUDENT_LEAD,
                'club_name': 'Robotics Club',
            },
            {
                'username': 'arjun',
                'email': 'arjun@example.com',
                'role': UserProfile.Role.STUDENT_LEAD,
                'club_name': 'Coding Club',
            },
        ]

        users = {}
        for spec in specs:
            user, created = User.objects.get_or_create(
                username=spec['username'],
                defaults={'email': spec['email']},
            )

            # Only set the demo password when the user is first created.
            if created:
                user.set_password('demo1234')
                user.email = spec['email']
                user.save()

            # Ensure the profile exists and matches the intended demo role/club.
            profile, _profile_created = UserProfile.objects.get_or_create(
                user=user,
                defaults={
                    'role': spec['role'],
                    'club_name': spec['club_name'],
                },
            )
            updates = []
            if profile.role != spec['role']:
                profile.role = spec['role']
                updates.append('role')
            if profile.club_name != spec['club_name']:
                profile.club_name = spec['club_name']
                updates.append('club_name')
            if updates:
                profile.save(update_fields=updates)

            users[spec['username']] = user
            status = 'created' if created else 'already exists'
            self.stdout.write(f"  - User '{user.username}' ({spec['role']}) {status}")

        return users

    def _seed_resources(self):
        """Create campus resources."""
        specs = [
            {
                'name': 'Seminar Hall A',
                'resource_type': Resource.ResourceType.ROOM,
                'capacity': 60,
                'description': 'Medium seminar hall with projector and whiteboard.',
                'is_active': True,
            },
            {
                'name': 'Main Auditorium',
                'resource_type': Resource.ResourceType.ROOM,
                'capacity': 300,
                'description': 'Large auditorium for events, talks, and performances.',
                'is_active': True,
            },
            {
                'name': 'Conference Room',
                'resource_type': Resource.ResourceType.ROOM,
                'capacity': 20,
                'description': 'Meeting room suitable for committee discussions.',
                'is_active': True,
            },
            {
                'name': 'Innovation Lab',
                'resource_type': Resource.ResourceType.ROOM,
                'capacity': 35,
                'description': 'Lab space for prototyping, workshops, and hack sessions.',
                'is_active': True,
            },
            {
                'name': 'Projector Kit',
                'resource_type': Resource.ResourceType.EQUIPMENT,
                'capacity': None,
                'description': 'Portable projector kit with HDMI and VGA adapters.',
                'is_active': True,
            },
            {
                'name': 'Sound System',
                'resource_type': Resource.ResourceType.EQUIPMENT,
                'capacity': None,
                'description': 'PA sound system with mixer and speakers.',
                'is_active': True,
            },
            {
                'name': 'Wireless Mic Set',
                'resource_type': Resource.ResourceType.EQUIPMENT,
                'capacity': None,
                'description': 'Set of wireless microphones for events and presentations.',
                'is_active': True,
            },
        ]

        resources = {}
        for spec in specs:
            resource, created = Resource.objects.get_or_create(
                name=spec['name'],
                defaults={
                    'resource_type': spec['resource_type'],
                    'capacity': spec['capacity'],
                    'description': spec['description'],
                    'is_active': spec['is_active'],
                },
            )
            resources[spec['name']] = resource
            status = 'created' if created else 'already exists'
            self.stdout.write(f"  - Resource '{resource.name}' {status}")

        return resources

    def _seed_bookings(self, users, resources):
        """Create a few non-overlapping future bookings."""
        # Use a stable near-future base time within the 14-day advance window.
        base = timezone.now().replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=1)
        # If "tomorrow 10:00" is somehow in the past (edge case), push forward.
        if base <= timezone.now():
            base = timezone.now() + timedelta(days=1)

        specs = [
            {
                'key': 'priya-seminar',
                'resource': resources['Seminar Hall A'],
                'user': users['priya'],
                'title': 'Robotics Club Planning Meeting',
                'start_time': base,
                'end_time': base + timedelta(hours=1, minutes=30),
                'status': Booking.Status.PENDING,
                'notes': 'Weekly planning session for the robotics showcase.',
            },
            {
                'key': 'arjun-innovation-lab',
                'resource': resources['Innovation Lab'],
                'user': users['arjun'],
                'title': 'Coding Club Hack Night Setup',
                'start_time': base + timedelta(hours=3),
                'end_time': base + timedelta(hours=5),
                'status': Booking.Status.APPROVED,
                'notes': 'Setup and coding practice for club members.',
            },
            {
                'key': 'priya-projector',
                'resource': resources['Projector Kit'],
                'user': users['priya'],
                'title': 'Projector for Robotics Demo',
                'start_time': base + timedelta(days=1, hours=2),
                'end_time': base + timedelta(days=1, hours=4),
                'status': Booking.Status.APPROVED,
                'notes': 'Needed for demo rehearsal.',
            },
            {
                'key': 'arjun-auditorium',
                'resource': resources['Main Auditorium'],
                'user': users['arjun'],
                'title': 'Coding Club Tech Talk',
                'start_time': base + timedelta(days=2),
                'end_time': base + timedelta(days=2, hours=2),
                'status': Booking.Status.PENDING,
                'notes': 'Guest speaker event (pending approval).',
            },
        ]

        bookings = []
        for spec in specs:
            # Use a stable lookup so repeated runs don't create duplicates when the
            # relative seed times change day-to-day.
            lookup = {
                'resource': spec['resource'],
                'user': spec['user'],
                'title': spec['title'],
            }
            defaults = {
                'start_time': spec['start_time'],
                'end_time': spec['end_time'],
                'status': spec['status'],
                'notes': spec['notes'],
            }
            booking, created = Booking.objects.get_or_create(**lookup, defaults=defaults)

            # Keep seed data deterministic if it already exists but differs.
            desired = {
                'start_time': spec['start_time'],
                'end_time': spec['end_time'],
                'status': spec['status'],
                'notes': spec['notes'],
            }
            updates = {
                field: value
                for field, value in desired.items()
                if getattr(booking, field) != value
            }
            if updates:
                # Use queryset update to avoid re-triggering model validation on
                # historical seed rows during idempotent re-runs.
                Booking.objects.filter(pk=booking.pk).update(**updates)
                for field, value in updates.items():
                    setattr(booking, field, value)

            bookings.append(booking)
            status = 'created' if created else 'already exists'
            self.stdout.write(
                f"  - Booking '{booking.title}' for {spec['user'].username} ({spec['status']}) {status}"
            )

        return bookings
