
from datetime import datetime

from django.conf import settings
from django.db import models
from django.utils import timezone

from courts.models import Court


class TimeSlot(models.Model):
    court = models.ForeignKey(
        Court,
        on_delete=models.CASCADE,
        related_name="time_slots"
    )
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    def __str__(self):
        return f"{self.court.name} - {self.date} ({self.start_time}-{self.end_time})"


class Booking(models.Model):
    class BookingStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        CONFIRMED = "CONFIRMED", "Confirmed"
        CANCELLED = "CANCELLED", "Cancelled"
        COMPLETED = "COMPLETED", "Completed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookings"
    )
    court = models.ForeignKey(
        Court,
        on_delete=models.PROTECT,
        related_name="bookings"
    )
    time_slot = models.ForeignKey(
        TimeSlot,
        on_delete=models.PROTECT,
        related_name="bookings"
    )
    status = models.CharField(
        max_length=20,
        choices=BookingStatus.choices,
        default=BookingStatus.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["time_slot"],
                condition=models.Q(
                    status__in=["PENDING", "CONFIRMED"]
                ),
                name="unique_active_booking_per_slot"
            )
        ]

    def __str__(self):
        return f"Booking #{self.id} - {self.user.username}"

    def has_ended(self):
        end = timezone.make_aware(
            datetime.combine(self.time_slot.date, self.time_slot.end_time)
        )
        return end <= timezone.now()

    def admin_status_change_allowed(self, new_status):
        """
        FR-37: PENDING/CONFIRMED -> CANCELLED,
        CONFIRMED -> COMPLETED only after the time slot has ended.
        Every other change is rejected.
        """
        S = self.BookingStatus

        if new_status == S.CANCELLED:
            return self.status in [S.PENDING, S.CONFIRMED]

        if new_status == S.COMPLETED:
            return self.status == S.CONFIRMED and self.has_ended()

        return False


class Payment(models.Model):
    class PaymentStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"
        FAILED = "FAILED", "Failed"
        REFUNDED = "REFUNDED", "Refunded"

    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name="payment"
    )
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment for booking #{self.booking.id}"
