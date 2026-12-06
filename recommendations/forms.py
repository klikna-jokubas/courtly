from decimal import Decimal

from django import forms

from courts.models import Court, SportType


class RecommendationForm(forms.Form):
    """FR-25: sport, city and max price; at least one is needed."""

    sport = forms.ModelChoiceField(
        queryset=SportType.objects.all(),
        required=False,
        empty_label="Any sport",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    city = forms.ChoiceField(
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    max_price = forms.DecimalField(
        label="Max price per hour (EUR)",
        required=False,
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.01"),
        error_messages={"min_value": "Price limit must be a positive number."},
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        cities = (
            Court.objects.filter(is_active=True)
            .values_list("sport_center__address__city", flat=True)
            .distinct()
            .order_by("sport_center__address__city")
        )
        self.fields["city"].choices = [("", "Any city")] + [(c, c) for c in cities]

    def clean(self):
        cleaned = super().clean()

        if not self.errors and not any(
            cleaned.get(name) for name in ["sport", "city", "max_price"]
        ):
            raise forms.ValidationError("Please choose at least one criterion.")

        return cleaned
