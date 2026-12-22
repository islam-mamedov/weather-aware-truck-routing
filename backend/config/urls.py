"""Root URL configuration: everything the API serves lives under ``/api/``."""

from django.urls import include, path

urlpatterns = [
    path("api/", include("planner.urls")),
]

handler404 = "planner.errors.not_found"
