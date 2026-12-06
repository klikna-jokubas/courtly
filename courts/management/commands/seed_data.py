import random
from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from bookings.models import Booking, Payment, TimeSlot
from courts.models import Address, Court, OpeningHours, SportCenter, SportType

SPORTS = ["Tennis", "Padelis", "Basketball", "Football", "Tinklinis", "Badminton"]

# (center name, city, street, number, [(court name, sport, price), ...])
CENTERS = [
    ("Vingis Sports Park", "Vilnius", "M. K. Čiurlionio g.", "100", [
        ("Vingis Tennis 1", "Tennis", "18.00"),
        ("Vingis Tennis 2", "Tennis", "22.00"),
        ("Vingis Football Field", "Football", "45.00"),
    ]),
    ("Padel Club Vilnius", "Vilnius", "Ukmergės g.", "220", [
        ("Padel Arena A", "Padelis", "24.00"),
        ("Padel Arena B", "Padelis", "28.00"),
    ]),
    ("Žalgiris Hall", "Kaunas", "Karaliaus Mindaugo pr.", "50", [
        ("Žalgiris Basketball Court", "Basketball", "35.00"),
        ("Žalgiris Volleyball Court", "Tinklinis", "25.00"),
    ]),
    ("Kaunas Tennis Club", "Kaunas", "Kovo 11-osios g.", "18", [
        ("Kaunas Clay Court", "Tennis", "15.00"),
        ("Kaunas Indoor Court", "Tennis", "20.00"),
        ("Kaunas Badminton Hall", "Badminton", "10.00"),
    ]),
    ("Klaipėda Sea Sports", "Klaipėda", "Taikos pr.", "61", [
        ("Beach Volleyball 1", "Tinklinis", "12.00"),
        ("Klaipėda Padel", "Padelis", "20.00"),
        ("Klaipėda Football Arena", "Football", "40.00"),
    ]),
    ("Šiauliai Arena", "Šiauliai", "Jonavos g.", "4", [
        ("Šiauliai Basketball Court", "Basketball", "25.00"),
        ("Šiauliai Badminton Court", "Badminton", "8.00"),
    ]),
]

HOURS = range(10, 21)  # time slots 10:00–21:00, one hour each


class Command(BaseCommand):
    help = "Fill the database with demo sport centers, courts, time slots and bookings."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7, help="Days of future time slots")

    @transaction.atomic
    def handle(self, *args, **options):
        random.seed(42)
        today = date.today()

        sports = {name: SportType.objects.get_or_create(name=name)[0] for name in SPORTS}

        courts = []
        for center_name, city, street, number, center_courts in CENTERS:
            center = SportCenter.objects.filter(name=center_name).first()
            if not center:
                address = Address.objects.create(city=city, street=street, building_number=number)
                center = SportCenter.objects.create(
                    name=center_name, address=address,
                    description=f"Sports center in {city}.",
                )
                for weekday in range(7):
                    OpeningHours.objects.create(
                        sport_center=center, weekday=weekday,
                        open_time=time(8), close_time=time(22),
                    )

            for court_name, sport, price in center_courts:
                court, _ = Court.objects.get_or_create(
                    name=court_name, sport_center=center,
                    defaults={
                        "sport_type": sports[sport],
                        "description": f"{sport} court at {center_name}.",
                        "price_per_hour": Decimal(price),
                    },
                )
                courts.append(court)

        # Future slots for booking, plus a few past days for demo history.
        slot_count = 0
        for court in courts:
            for day in range(-3, options["days"]):
                for hour in HOURS:
                    _, created = TimeSlot.objects.get_or_create(
                        court=court, date=today + timedelta(days=day),
                        start_time=time(hour), end_time=time(hour + 1),
                    )
                    slot_count += created

        # Demo users with some bookings so recommendations have history/popularity.
        booking_count = 0
        for username in ["demo1", "demo2", "demo3"]:
            user, created = User.objects.get_or_create(
                username=username, defaults={"email": f"{username}@example.com"}
            )
            if created:
                user.set_password("demo12345")
                user.save()

            if user.bookings.exists():
                continue

            for court in random.sample(courts, 4):
                past = random.choice([True, False])
                slots = TimeSlot.objects.filter(court=court).exclude(
                    bookings__status__in=["PENDING", "CONFIRMED", "COMPLETED"]
                )
                slots = slots.filter(date__lt=today) if past else slots.filter(date__gt=today)
                slot = slots.order_by("?").first()
                if not slot:
                    continue

                booking = Booking.objects.create(
                    user=user, court=court, time_slot=slot,
                    status="COMPLETED" if past else "CONFIRMED",
                )
                Payment.objects.create(
                    booking=booking, amount=court.price_per_hour,
                    status=Payment.PaymentStatus.PAID,
                )
                booking_count += 1

        self.stdout.write(self.style.SUCCESS(
            f"Done: {len(courts)} courts, {slot_count} new time slots, "
            f"{booking_count} new bookings. Demo users: demo1/demo2/demo3 (password demo12345)."
        ))
