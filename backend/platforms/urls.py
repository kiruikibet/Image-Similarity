"""Platform URL routes — mounted at /api/v1/ by config/urls.py (Day 5)."""

from django.urls import path

from .views import (
    CredentialListCreateView,
    CredentialRevokeView,
    PlatformDetailView,
    PlatformListCreateView,
)

urlpatterns = [
    path("platforms/", PlatformListCreateView.as_view(), name="platform_list_create"),
    path("platforms/<uuid:platform_id>/", PlatformDetailView.as_view(), name="platform_detail"),
    path(
        "platforms/<uuid:platform_id>/credentials/",
        CredentialListCreateView.as_view(),
        name="credential_list_create",
    ),
    path(
        "platforms/<uuid:platform_id>/credentials/<uuid:credential_id>/revoke/",
        CredentialRevokeView.as_view(),
        name="credential_revoke",
    ),
]
