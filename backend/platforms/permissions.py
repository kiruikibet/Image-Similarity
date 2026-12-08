"""Permissions that understand PlatformPrincipal (docs/database-schema.md §3.3)."""

from rest_framework.permissions import BasePermission

from .authentication import PlatformPrincipal


class IsPlatform(BasePermission):
    """Authenticated by a valid platform API key."""

    def has_permission(self, request, view):
        return isinstance(request.user, PlatformPrincipal) and request.user.is_authenticated
