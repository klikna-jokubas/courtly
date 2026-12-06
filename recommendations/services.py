"""
Prepares data for the DI component, checks its answer (NFR-25)
and builds explanations from stored court data only (NFR-24).
"""

from collections import Counter

from django.db.models import Count, Q

from bookings.models import Booking
from courts.models import Court
from . import engine

MAX_RESULTS = 5


class RecommendationError(Exception):
    """The DI component failed or returned an invalid answer."""


def get_candidates(criteria):
    """FR-26: only active courts that match every given criterion."""
    courts = (
        Court.objects
        .filter(is_active=True)
        .select_related("sport_type", "sport_center__address")
        .annotate(
            times_booked=Count(
                "bookings",
                filter=Q(bookings__status__in=[
                    Booking.BookingStatus.CONFIRMED,
                    Booking.BookingStatus.COMPLETED,
                ]),
            )
        )
    )

    if criteria.get("sport"):
        courts = courts.filter(sport_type=criteria["sport"])

    if criteria.get("city"):
        courts = courts.filter(sport_center__address__city=criteria["city"])

    if criteria.get("max_price"):
        courts = courts.filter(price_per_hour__lte=criteria["max_price"])

    return list(courts)


def _matches_criteria(court, criteria):
    if not court.is_active:
        return False
    if criteria.get("sport") and court.sport_type_id != criteria["sport"].id:
        return False
    if criteria.get("city") and court.sport_center.address.city != criteria["city"]:
        return False
    if criteria.get("max_price") and court.price_per_hour > criteria["max_price"]:
        return False
    return True


def get_user_history(user):
    """How often the user booked each sport and city (cancelled ones ignored)."""
    if not user.is_authenticated:
        return Counter(), Counter()

    bookings = (
        Booking.objects
        .filter(user=user)
        .exclude(status=Booking.BookingStatus.CANCELLED)
        .select_related("court__sport_type", "court__sport_center__address")
    )

    sports = Counter(b.court.sport_type.name for b in bookings)
    cities = Counter(b.court.sport_center.address.city for b in bookings)
    return sports, cities


def _normalize(value, low, high):
    if high == low:
        return 0.0
    return float((value - low) / (high - low))


def build_features(candidates, criteria, history):
    """Turns courts and the user's wishes into numbers for the DI component."""
    prices = [court.price_per_hour for court in candidates]
    popularity = [court.times_booked for court in candidates]

    courts = [
        {
            "id": court.id,
            "features": {
                f"sport={court.sport_type.name}": 1,
                f"city={court.sport_center.address.city}": 1,
                "price": _normalize(court.price_per_hour, min(prices), max(prices)),
                "popularity": _normalize(court.times_booked, min(popularity), max(popularity)),
            },
        }
        for court in candidates
    ]

    # Ideal court: cheapest, most popular, chosen sport/city
    # (or the sports/cities the user booked before).
    target = {"price": 0.0, "popularity": 1.0}
    sports, cities = history

    if criteria.get("sport"):
        target[f"sport={criteria['sport'].name}"] = 1
    else:
        total = sum(sports.values())
        for name, count in sports.items():
            target[f"sport={name}"] = count / total

    if criteria.get("city"):
        target[f"city={criteria['city']}"] = 1
    else:
        total = sum(cities.values())
        for name, count in cities.items():
            target[f"city={name}"] = count / total

    return courts, target


def explain(court, criteria, history, cheapest_price):
    """NFR-24: reasons use only criteria and stored court data."""
    sport = court.sport_type.name
    city = court.sport_center.address.city
    sports, cities = history
    reasons = []

    if criteria.get("sport"):
        reasons.append(f"Sport matches your choice: {sport}.")
    elif sports.get(sport):
        reasons.append(f"You have booked {sport} courts before.")

    if criteria.get("city"):
        reasons.append(f"Located in {city}, as requested.")
    elif cities.get(city):
        reasons.append(f"Located in {city}, where you have booked before.")

    if criteria.get("max_price"):
        difference = criteria["max_price"] - court.price_per_hour
        if difference > 0:
            reasons.append(
                f"€{court.price_per_hour:.2f}/hour – €{difference:.2f} below "
                f"your limit of €{criteria['max_price']:.2f}."
            )
        else:
            reasons.append(f"€{court.price_per_hour:.2f}/hour – exactly at your price limit.")
    elif court.price_per_hour == cheapest_price:
        reasons.append(f"The lowest price among matching courts: €{court.price_per_hour:.2f}/hour.")

    if court.times_booked:
        reasons.append(f"Booked {court.times_booked} time(s) by Courtly users.")

    return reasons


def recommend(criteria, user):
    """
    Returns a list of recommendations (may be empty when nothing matches).
    Raises RecommendationError when the DI component fails (NFR-25).
    """
    candidates = get_candidates(criteria)
    if not candidates:
        return []

    history = get_user_history(user)
    courts, target = build_features(candidates, criteria, history)

    try:
        ranking = engine.rank_courts(courts, target, limit=MAX_RESULTS)
    except Exception as error:
        raise RecommendationError("The DI component did not respond.") from error

    # NFR-25: reject answers that point to unknown, inactive
    # or non-matching courts.
    by_id = {court.id: court for court in candidates}
    ids = [court_id for court_id, _ in ranking]

    if not ids or len(ids) != len(set(ids)) or any(i not in by_id for i in ids):
        raise RecommendationError("The DI component returned unknown courts.")

    fresh = Court.objects.select_related("sport_center__address").in_bulk(ids)
    if any(i not in fresh or not _matches_criteria(fresh[i], criteria) for i in ids):
        raise RecommendationError("The DI component returned invalid courts.")

    cheapest = min(court.price_per_hour for court in candidates)

    return [
        {
            "rank": position,
            "court": by_id[court_id],
            "reasons": explain(by_id[court_id], criteria, history, cheapest),
        }
        for position, (court_id, _distance) in enumerate(ranking, start=1)
    ]
