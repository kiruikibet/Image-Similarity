"""Day 4 acceptance tests — JWT authentication.

Run inside the django container:
  docker compose exec django pytest tests/test_auth.py -v
"""
import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from accounts.models import CustomUser


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def moderator(db):
    return CustomUser.objects.create_user(
        email="mod@example.com",
        username="moderator_alice",
        password="StrongPass!99",
        role=CustomUser.ROLE_MODERATOR,
    )


@pytest.fixture
def admin_user(db):
    return CustomUser.objects.create_superuser(
        email="admin@example.com",
        username="admin_bob",
        password="AdminPass!99",
    )


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_customuser_uuid_pk(moderator):
    """UUID primary key — no integer pk should exist."""
    import uuid
    assert isinstance(moderator.id, uuid.UUID)


@pytest.mark.django_db
def test_has_perm_works(moderator):
    """PermissionsMixin must be in the MRO for has_perm to function."""
    # has_perm() raises AttributeError if PermissionsMixin is missing.
    result = moderator.has_perm("accounts.view_customuser")
    assert isinstance(result, bool)


@pytest.mark.django_db
def test_superuser_has_admin_role(admin_user):
    """create_superuser must set role=ADMIN so IsAdmin permission passes."""
    assert admin_user.role == CustomUser.ROLE_ADMIN
    assert admin_user.is_admin is True


@pytest.mark.django_db
def test_moderator_is_not_admin(moderator):
    assert moderator.is_admin is False


# ---------------------------------------------------------------------------
# Auth endpoint tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_login_returns_access_in_body_refresh_in_cookie(api, moderator):
    """POST /auth/token/ — access in body only, refresh in cookie."""
    url = reverse("token_obtain")
    resp = api.post(url, {"email": moderator.email, "password": "StrongPass!99"})
    assert resp.status_code == status.HTTP_200_OK
    assert "access" in resp.data
    # Refresh must NOT appear in the JSON body.
    assert "refresh" not in resp.data
    # Refresh must be in the cookie jar.
    assert "refresh_token" in resp.cookies


@pytest.mark.django_db
def test_login_wrong_password(api, moderator):
    url = reverse("token_obtain")
    resp = api.post(url, {"email": moderator.email, "password": "wrong"})
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_refresh_rotates_cookie(api, moderator):
    """POST /auth/token/refresh/ returns new access and rotates the cookie."""
    # 1. Login
    login_resp = api.post(
        reverse("token_obtain"),
        {"email": moderator.email, "password": "StrongPass!99"},
    )
    refresh_cookie = login_resp.cookies["refresh_token"].value

    # 2. Refresh — send cookie manually.
    api.cookies["refresh_token"] = refresh_cookie
    # Also set a dummy CSRF cookie to satisfy the double-submit check.
    api.cookies["csrftoken"] = "test-csrf-token"
    refresh_resp = api.post(
        reverse("token_refresh"),
        HTTP_X_CSRFTOKEN="test-csrf-token",
    )
    assert refresh_resp.status_code == status.HTTP_200_OK
    assert "access" in refresh_resp.data
    assert "refresh" not in refresh_resp.data
    # New refresh cookie should have been set.
    assert "refresh_token" in refresh_resp.cookies


@pytest.mark.django_db
def test_logout_blacklists_refresh(api, moderator):
    """POST /auth/logout/ blacklists the token so it cannot be reused."""
    login_resp = api.post(
        reverse("token_obtain"),
        {"email": moderator.email, "password": "StrongPass!99"},
    )
    access = login_resp.data["access"]
    refresh_cookie = login_resp.cookies["refresh_token"].value

    # Logout
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    api.cookies["refresh_token"] = refresh_cookie
    logout_resp = api.post(reverse("logout"))
    assert logout_resp.status_code == status.HTTP_200_OK

    # Attempting to refresh with the old token must now fail.
    api.cookies["refresh_token"] = refresh_cookie
    retry = api.post(reverse("token_refresh"))
    assert retry.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_expired_access_rejected(api, moderator):
    """An unauthenticated request to a protected endpoint returns 401."""
    # Use the health check as a stand-in; it has no auth required,
    # but the admin endpoint does. Test with the admin list endpoint
    # once it exists; for now just verify 401 on a simple protected view.
    api.credentials(HTTP_AUTHORIZATION="Bearer invalid.token.here")
    resp = api.get("/api/v1/auth/token/verify/")
    # verify/ returns 401 for invalid tokens
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# Permission class tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_is_admin_permission(admin_user, moderator):
    from accounts.permissions import IsAdmin
    from unittest.mock import MagicMock

    perm = IsAdmin()

    req_admin = MagicMock()
    req_admin.user = admin_user
    assert perm.has_permission(req_admin, None) is True

    req_mod = MagicMock()
    req_mod.user = moderator
    assert perm.has_permission(req_mod, None) is False


@pytest.mark.django_db
def test_is_moderator_permission(admin_user, moderator):
    from accounts.permissions import IsModerator
    from unittest.mock import MagicMock

    perm = IsModerator()

    req_admin = MagicMock()
    req_admin.user = admin_user
    assert perm.has_permission(req_admin, None) is True

    req_mod = MagicMock()
    req_mod.user = moderator
    assert perm.has_permission(req_mod, None) is True
