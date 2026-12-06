from django.urls import path

from . import views

urlpatterns = [
    path("courts/", views.court_list, name="admin_court_list"),
    path("courts/add/", views.court_create, name="admin_court_create"),
    path("courts/<int:court_id>/edit/", views.court_edit, name="admin_court_edit"),
    path(
        "courts/<int:court_id>/deactivate/",
        views.court_deactivate,
        name="admin_court_deactivate",
    ),
    path("bookings/", views.booking_list, name="admin_booking_list"),
    path(
        "bookings/<int:booking_id>/",
        views.booking_detail,
        name="admin_booking_detail",
    ),
    path(
        "bookings/<int:booking_id>/status/",
        views.booking_change_status,
        name="admin_booking_change_status",
    ),
]
