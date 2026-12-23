from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Booking, Resource, UserProfile


class BookingAndAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.student = User.objects.create_user(
            username='student_lead', password='demo1234'
        )
        cls.other_student = User.objects.create_user(
            username='other_lead', password='demo1234'
        )
        cls.faculty_admin = User.objects.create_user(
            username='faculty_admin', password='demo1234'
        )
        admin_profile = cls.faculty_admin.profile
        admin_profile.role = UserProfile.Role.FACULTY_ADMIN
        admin_profile.save(update_fields=['role'])

        cls.resource = Resource.objects.create(
            name='Seminar Hall A',
            resource_type=Resource.ResourceType.ROOM,
            capacity=60,
            is_active=True,
        )

    def _make_booking(self, user, title, start_time, end_time, status=Booking.Status.PENDING):
        return Booking.objects.create(
            resource=self.resource,
            user=user,
            title=title,
            start_time=start_time,
            end_time=end_time,
            status=status,
        )

    def test_overlapping_booking_rejected_for_pending_and_approved(self):
        start = timezone.now() + timedelta(days=1)
        end = start + timedelta(hours=2)

        for status in (Booking.Status.PENDING, Booking.Status.APPROVED):
            with self.subTest(existing_status=status):
                Booking.objects.all().delete()
                self._make_booking(
                    self.student, 'Existing event', start, end, status=status
                )
                overlapping = Booking(
                    resource=self.resource,
                    user=self.other_student,
                    title='Conflicting event',
                    start_time=start + timedelta(hours=1),
                    end_time=end + timedelta(hours=1),
                )
                with self.assertRaises(ValidationError) as ctx:
                    overlapping.full_clean()
                self.assertIn('start_time', ctx.exception.message_dict)

    def test_booking_more_than_14_days_ahead_rejected(self):
        start = timezone.now() + timedelta(days=15)
        too_far = Booking(
            resource=self.resource,
            user=self.student,
            title='Too far ahead',
            start_time=start,
            end_time=start + timedelta(hours=1),
        )
        with self.assertRaises(ValidationError) as ctx:
            too_far.full_clean()
        self.assertIn('start_time', ctx.exception.message_dict)

    def test_manage_bookings_requires_admin_role(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('manage_bookings')).status_code, 403)

        self.client.force_login(self.faculty_admin)
        self.assertEqual(self.client.get(reverse('manage_bookings')).status_code, 200)

    def test_student_cannot_cancel_another_users_booking(self):
        start = timezone.now() + timedelta(days=1)
        self._make_booking(
            self.student, 'Own event', start, start + timedelta(hours=1)
        )
        other_booking = self._make_booking(
            self.other_student,
            'Other user event',
            start + timedelta(hours=2),
            start + timedelta(hours=3),
        )

        self.client.force_login(self.student)
        response = self.client.post(reverse('cancel_booking', args=[other_booking.pk]))
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(
            any(
                'cannot cancel' in str(message)
                for message in get_messages(response.wsgi_request)
            )
        )
        other_booking.refresh_from_db()
        self.assertEqual(other_booking.status, Booking.Status.PENDING)

    def test_availability_api_returns_only_pending_and_approved(self):
        start = timezone.now() + timedelta(days=1)
        end = start + timedelta(hours=1)
        bookings = {
            status: self._make_booking(
                self.student, f'Event {status}', start, end, status=status
            )
            for status in Booking.Status.values
        }

        self.client.force_login(self.student)
        response = self.client.get(
            reverse('resource_bookings_api', args=[self.resource.pk])
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['resource_id'], self.resource.pk)
        self.assertEqual(
            {item['id'] for item in data['bookings']},
            {
                bookings[Booking.Status.PENDING].pk,
                bookings[Booking.Status.APPROVED].pk,
            },
        )
        self.assertEqual(
            {item['status'] for item in data['bookings']},
            {Booking.Status.PENDING, Booking.Status.APPROVED},
        )
