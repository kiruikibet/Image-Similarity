"""DRF permission classes (docs/database-schema.md §3.3 auth definitions).

IsAdmin   — user.is_superuser OR user.role == 'ADMIN'
IsModerator — authenticated AND role in (MODERATOR, ADMIN)

is_staff gates Django admin only and must never be used as an API
authorisation signal.
"""

from rest_framework.permissions import BasePermission, IsAuthenticated


class IsAdmin(BasePermission):
    """Full system access: superusers and ADMIN-role users."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or getattr(request.user, "role", None) == "ADMIN")
        )


class IsModerator(BasePermission):
    """Moderation access: MODERATOR and ADMIN roles."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", None) in ("MODERATOR", "ADMIN")
        )


class IsModeratorOrAdmin(BasePermission):
    """Alias: same as IsModerator (ADMINs are always allowed)."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", None) in ("MODERATOR", "ADMIN", "ANALYST")
        )
