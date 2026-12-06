from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from bookings.models import Booking
from courts.models import Court
from .decorators import admin_required
from .forms import BookingFilterForm, BookingStatusForm, CourtForm


# ---------- Courts (T-13, T-14, T-15) ----------

@admin_required
def court_list(request):
    courts = (
        Court.objects
        .select_related("sport_center__address", "sport_type")
        .order_by("-is_active", "name")
    )

    return render(request, "management/court_list.html", {
        "courts": courts,
    })


@admin_required
def court_create(request):
    if request.method == "POST":
        form = CourtForm(request.POST)

        if form.is_valid():
            court = form.save()
            messages.success(request, f"Court \"{court.name}\" has been added.")
            return redirect("admin_court_list")

        messages.error(request, "Please correct the highlighted fields.")
    else:
        form = CourtForm()

    return render(request, "management/court_form.html", {
        "form": form,
        "title": "Add court",
    })


@admin_required
def court_edit(request, court_id):
    court = get_object_or_404(Court, id=court_id)

    if request.method == "POST":
        form = CourtForm(request.POST, instance=court, editing=True)

        if form.is_valid():
            form.save()
            messages.success(request, f"Court \"{court.name}\" has been updated.")
            return redirect("admin_court_list")

        messages.error(
            request,
            "Changes were not saved. Please correct the highlighted fields."
        )
    else:
        form = CourtForm(instance=court, editing=True)

    return render(request, "management/court_form.html", {
        "form": form,
        "title": f"Edit court: {court.name}",
        "court": court,
    })


@admin_required
def court_deactivate(request, court_id):
    court = get_object_or_404(Court, id=court_id)

    if not court.is_active:
        messages.info(request, "This court is already removed from the active list.")
        return redirect("admin_court_list")

    if request.method == "POST":
        # FR-33: the court and its past bookings are kept, only hidden.
        court.is_active = False
        court.save(update_fields=["is_active"])

        messages.success(
            request,
            "Court removed from the active list. Previous booking data has been kept."
        )
        return redirect("admin_court_list")

    return render(request, "management/court_confirm_deactivate.html", {
        "court": court,
    })


# ---------- Bookings (T-16) ----------

@admin_required
def booking_list(request):
    bookings = (
        Booking.objects
        .select_related("user", "court", "time_slot")
        .prefetch_related("payment")
        .order_by("-time_slot__date", "-time_slot__start_time")
    )

    form = BookingFilterForm(request.GET or None)

    if form.is_valid():
        if form.cleaned_data["date"]:
            bookings = bookings.filter(time_slot__date=form.cleaned_data["date"])

        if form.cleaned_data["status"]:
            bookings = bookings.filter(status=form.cleaned_data["status"])

    return render(request, "management/booking_list.html", {
        "bookings": bookings,
        "form": form,
        "filtered": bool(request.GET),
    })


def _allowed_statuses(booking):
    return [
        (value, label)
        for value, label in Booking.BookingStatus.choices
        if booking.admin_status_change_allowed(value)
    ]


@admin_required
def booking_detail(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("user", "court", "time_slot"),
        id=booking_id,
    )

    payment = getattr(booking, "payment", None)
    status_form = BookingStatusForm()
    status_form.fields["status"].choices = _allowed_statuses(booking)

    return render(request, "management/booking_detail.html", {
        "booking": booking,
        "payment": payment,
        "status_form": status_form,
        "can_change": bool(status_form.fields["status"].choices),
    })


@admin_required
@require_POST
def booking_change_status(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("time_slot"),
        id=booking_id,
    )

    form = BookingStatusForm(request.POST)

    if form.is_valid() and booking.admin_status_change_allowed(
        form.cleaned_data["status"]
    ):
        # FR-37: payment status is not changed here.
        booking.status = form.cleaned_data["status"]
        booking.save(update_fields=["status"])
        messages.success(request, "Booking status updated.")
    else:
        messages.error(
            request,
            "The selected status change is not allowed. Booking status was not changed."
        )

    return redirect("admin_booking_detail", booking_id=booking.id)
