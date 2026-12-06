from decimal import Decimal

from django import forms

from bookings.models import Booking
from courts.models import Court


class CourtForm(forms.ModelForm):
    """FR-29 / FR-30 / FR-31: create and edit a court."""

    price_per_hour = forms.DecimalField(
        label="Price per hour (EUR)",
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )

    class Meta:
        model = Court
        fields = [
            "name",
            "description",
            "sport_center",
            "sport_type",
            "price_per_hour",
            "is_active",
        ]
        labels = {
            "sport_center": "Sport center (address)",
            "is_active": "Active (visible to users)",
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "sport_center": forms.Select(attrs={"class": "form-select"}),
            "sport_type": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, editing=False, **kwargs):
        super().__init__(*args, **kwargs)

        # Description is optional in the model, but required by FR-30.
        self.fields["description"].required = True

        # Show the address next to the sport center name.
        self.fields["sport_center"].label_from_instance = (
            lambda center: f"{center.name} – {center.address}"
        )

        # FR-31: editing changes data only; removal is a separate action (FR-32).
        if editing:
            del self.fields["is_active"]


class BookingFilterForm(forms.Form):
    """FR-35: filter all bookings by exact date and status."""

    date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    status = forms.ChoiceField(
        required=False,
        choices=[("", "All statuses")] + list(Booking.BookingStatus.choices),
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class BookingStatusForm(forms.Form):
    """FR-37: status change chosen by the administrator."""

    status = forms.ChoiceField(
        choices=Booking.BookingStatus.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
