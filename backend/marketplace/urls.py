"""Marketplace URL routes — mounted at /api/v1/ by config/urls.py."""

from django.urls import path

from .views import ListingSubmitView

urlpatterns = [
    path("listings/", ListingSubmitView.as_view(), name="listing_submit"),
]
