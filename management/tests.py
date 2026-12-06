from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from bookings.models import Booking, Payment, TimeSlot
from courts.models import Address, Court, SportCenter, SportType


class AdminTestData(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="pass12345", is_staff=True)
        self.user = User.objects.create_user("user", password="pass12345")

        self.tennis = SportType.objects.create(name="Tennis")
        address = Address.objects.create(city="Kaunas", street="Main", building_number="1")
        self.center = SportCenter.objects.create(name="Center", address=address)
        self.court = Court.objects.create(
            sport_center=self.center, sport_type=self.tennis,
            name="Court A", description="Nice", price_per_hour=Decimal("10.00"),
        )

    def make_booking(self, status, days=1):
        slot = TimeSlot.objects.create(
            court=self.court, date=date.today() + timedelta(days=days),
            start_time=time(10), end_time=time(11),
        )
        booking = Booking.objects.create(
            user=self.user, court=self.court, time_slot=slot, status=status,
        )
        Payment.objects.create(booking=booking, amount=Decimal("10.00"))
        return booking


class AccessControlTests(AdminTestData):
    """FR-38 / NFR-26"""

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("admin_court_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_regular_user_gets_403(self):
        self.client.login(username="user", password="pass12345")
        for url in [
            reverse("admin_court_list"),
            reverse("admin_court_create"),
            reverse("admin_booking_list"),
        ]:
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_regular_user_cannot_deactivate_by_direct_post(self):
        self.client.login(username="user", password="pass12345")
        self.client.post(reverse("admin_court_deactivate", args=[self.court.id]))
        self.court.refresh_from_db()
        self.assertTrue(self.court.is_active)

    def test_admin_has_access(self):
        self.client.login(username="admin", password="pass12345")
        self.assertEqual(self.client.get(reverse("admin_court_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin_booking_list")).status_code, 200)


class CourtManagementTests(AdminTestData):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password="pass12345")

    def court_data(self, **changes):
        data = {
            "name": "New Court", "description": "Indoor",
            "sport_center": self.center.id, "sport_type": self.tennis.id,
            "price_per_hour": "15.50", "is_active": "on",
        }
        data.update(changes)
        return data

    def test_add_court(self):  # FR-29
        self.client.post(reverse("admin_court_create"), self.court_data())
        court = Court.objects.get(name="New Court")
        self.assertEqual(court.price_per_hour, Decimal("15.50"))
        self.assertContains(self.client.get(reverse("court_list")), "New Court")

    def test_inactive_new_court_hidden_from_users(self):  # FR-29
        data = self.court_data()
        del data["is_active"]
        self.client.post(reverse("admin_court_create"), data)
        self.assertNotContains(self.client.get(reverse("court_list")), "New Court")
        self.assertContains(self.client.get(reverse("admin_court_list")), "New Court")

    def test_invalid_court_data_not_saved(self):  # FR-30
        for bad in [{"price_per_hour": "-5"}, {"price_per_hour": "1.234"},
                    {"description": ""}, {"name": ""}]:
            response = self.client.post(reverse("admin_court_create"), self.court_data(**bad))
            self.assertEqual(response.status_code, 200)
        self.assertFalse(Court.objects.filter(name="New Court").exists())

    def test_edit_court(self):  # FR-31
        self.client.post(
            reverse("admin_court_edit", args=[self.court.id]),
            self.court_data(name="Renamed", price_per_hour="20.00"),
        )
        self.court.refresh_from_db()
        self.assertEqual(self.court.name, "Renamed")
        self.assertEqual(self.court.price_per_hour, Decimal("20.00"))

    def test_failed_edit_keeps_old_values(self):  # NFR-12
        self.client.post(
            reverse("admin_court_edit", args=[self.court.id]),
            self.court_data(name="Renamed", price_per_hour="0"),
        )
        self.court.refresh_from_db()
        self.assertEqual(self.court.name, "Court A")

    def test_deactivate_needs_confirmation(self):  # FR-32
        response = self.client.get(reverse("admin_court_deactivate", args=[self.court.id]))
        self.assertContains(response, "Court A")
        self.court.refresh_from_db()
        self.assertTrue(self.court.is_active)

    def test_deactivate_keeps_bookings(self):  # FR-33
        booking = self.make_booking(Booking.BookingStatus.CONFIRMED)
        self.client.post(reverse("admin_court_deactivate", args=[self.court.id]))

        self.court.refresh_from_db()
        self.assertFalse(self.court.is_active)
        self.assertTrue(Booking.objects.filter(id=booking.id).exists())
        self.assertNotContains(self.client.get(reverse("court_list")), "Court A")
        self.assertEqual(
            self.client.get(reverse("court_detail", args=[self.court.id])).status_code, 404
        )
        self.assertEqual(
            self.client.get(reverse("create_booking", args=[self.court.id])).status_code, 404
        )


class BookingManagementTests(AdminTestData):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password="pass12345")

    def test_list_shows_all_users_bookings(self):  # FR-34
        self.make_booking(Booking.BookingStatus.PENDING)
        response = self.client.get(reverse("admin_booking_list"))
        self.assertContains(response, "user")
        self.assertContains(response, "Court A")
        self.assertContains(response, "€10.00")

    def test_filters(self):  # FR-35
        pending = self.make_booking(Booking.BookingStatus.PENDING, days=1)
        confirmed = self.make_booking(Booking.BookingStatus.CONFIRMED, days=2)
        url = reverse("admin_booking_list")

        response = self.client.get(url, {"status": "CONFIRMED"})
        self.assertEqual(list(response.context["bookings"]), [confirmed])

        response = self.client.get(url, {"date": pending.time_slot.date.isoformat()})
        self.assertEqual(list(response.context["bookings"]), [pending])

        response = self.client.get(url, {
            "date": pending.time_slot.date.isoformat(), "status": "CONFIRMED",
        })
        self.assertContains(response, "No bookings found")

    def test_detail(self):  # FR-36
        booking = self.make_booking(Booking.BookingStatus.PENDING)
        response = self.client.get(reverse("admin_booking_detail", args=[booking.id]))
        self.assertContains(response, f"Booking #{booking.id}")
        self.assertContains(response, "PENDING")

    def change(self, booking, status):
        self.client.post(
            reverse("admin_booking_change_status", args=[booking.id]), {"status": status}
        )
        booking.refresh_from_db()
        return booking.status

    def test_cancel_allowed_and_payment_untouched(self):  # FR-37
        booking = self.make_booking(Booking.BookingStatus.CONFIRMED)
        self.assertEqual(self.change(booking, "CANCELLED"), "CANCELLED")
        self.assertEqual(booking.payment.status, Payment.PaymentStatus.PENDING)

    def test_complete_only_after_slot_ended(self):  # FR-37
        future = self.make_booking(Booking.BookingStatus.CONFIRMED, days=1)
        self.assertEqual(self.change(future, "COMPLETED"), "CONFIRMED")

        past = self.make_booking(Booking.BookingStatus.CONFIRMED, days=-1)
        self.assertEqual(self.change(past, "COMPLETED"), "COMPLETED")

    def test_other_changes_rejected(self):  # FR-37
        cancelled = self.make_booking(Booking.BookingStatus.CANCELLED)
        self.assertEqual(self.change(cancelled, "CONFIRMED"), "CANCELLED")

        pending = self.make_booking(Booking.BookingStatus.PENDING, days=-2)
        self.assertEqual(self.change(pending, "COMPLETED"), "PENDING")
