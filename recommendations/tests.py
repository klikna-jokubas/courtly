from datetime import date, time, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from bookings.models import Booking, TimeSlot
from courts.models import Address, Court, SportCenter, SportType


class RecommendationTests(TestCase):
    def setUp(self):
        self.tennis = SportType.objects.create(name="Tennis")
        self.padel = SportType.objects.create(name="Padel")

        kaunas = SportCenter.objects.create(
            name="Kaunas Center",
            address=Address.objects.create(city="Kaunas", street="A", building_number="1"),
        )
        vilnius = SportCenter.objects.create(
            name="Vilnius Center",
            address=Address.objects.create(city="Vilnius", street="B", building_number="2"),
        )

        def court(name, center, sport, price, active=True):
            return Court.objects.create(
                name=name, sport_center=center, sport_type=sport,
                description="x", price_per_hour=Decimal(price), is_active=active,
            )

        self.cheap = court("Cheap Tennis", kaunas, self.tennis, "8.00")
        self.pricey = court("Pricey Tennis", kaunas, self.tennis, "20.00")
        self.padel_court = court("Padel Court", vilnius, self.padel, "12.00")
        self.inactive = court("Closed Tennis", kaunas, self.tennis, "5.00", active=False)

        self.url = reverse("recommendations")

    def get(self, **params):
        return self.client.get(self.url, params)

    def names(self, response):
        return [item["court"].name for item in response.context["results"]]

    def test_page_opens_without_query(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["results"])

    def test_only_active_matching_courts(self):  # FR-26, FR-33
        response = self.get(sport=self.tennis.id)
        self.assertCountEqual(self.names(response), ["Cheap Tennis", "Pricey Tennis"])

    def test_all_criteria_applied(self):  # FR-26
        response = self.get(sport=self.tennis.id, city="Kaunas", max_price="10")
        self.assertEqual(self.names(response), ["Cheap Tennis"])

    def test_cheaper_court_ranked_first(self):
        response = self.get(city="Kaunas")
        self.assertEqual(self.names(response)[0], "Cheap Tennis")

    def test_explanations_and_link(self):  # FR-27, NFR-24
        response = self.get(sport=self.tennis.id, max_price="10")
        self.assertContains(response, "Sport matches your choice: Tennis.")
        self.assertContains(response, "€2.00 below your limit of €10.00")
        self.assertContains(response, reverse("court_detail", args=[self.cheap.id]))

    def test_history_used_when_no_sport_given(self):
        user = User.objects.create_user("u", password="pass12345")
        slot = TimeSlot.objects.create(
            court=self.padel_court, date=date.today() - timedelta(days=3),
            start_time=time(9), end_time=time(10),
        )
        Booking.objects.create(
            user=user, court=self.padel_court, time_slot=slot,
            status=Booking.BookingStatus.COMPLETED,
        )
        self.client.login(username="u", password="pass12345")

        response = self.get(max_price="30")
        self.assertEqual(self.names(response)[0], "Padel Court")
        self.assertContains(response, "You have booked Padel courts before.")

    def test_no_matches_message(self):  # FR-28
        response = self.get(max_price="1")
        self.assertEqual(response.context["results"], [])
        self.assertContains(response, "No active courts match your criteria")

    def test_invalid_price_not_sent_to_engine(self):  # FR-28, NFR-11
        with mock.patch("recommendations.services.engine.rank_courts") as rank:
            for bad in ["-5", "0", "abc"]:
                response = self.get(max_price=bad)
                self.assertIsNone(response.context["results"])
            rank.assert_not_called()

    def test_no_criteria_rejected(self):  # FR-25
        response = self.get(sport="", city="", max_price="")
        self.assertContains(response, "Please choose at least one criterion.")

    def test_engine_failure_shows_error(self):  # NFR-25
        with mock.patch(
            "recommendations.services.engine.rank_courts", side_effect=RuntimeError
        ):
            response = self.get(city="Kaunas")
        self.assertContains(response, "could not get recommendations")
        self.assertNotContains(response, "No active courts match")

    def test_invalid_engine_answer_rejected(self):  # NFR-25
        bad_answers = [
            [(self.inactive.id, 0.0)],     # inactive court
            [(self.padel_court.id, 0.0)],  # does not match city
            [(99999, 0.0)],                # does not exist
        ]
        for answer in bad_answers:
            with mock.patch(
                "recommendations.services.engine.rank_courts", return_value=answer
            ):
                response = self.get(city="Kaunas")
            self.assertIsNotNone(response.context["error"])
