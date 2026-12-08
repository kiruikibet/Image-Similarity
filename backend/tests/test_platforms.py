"""Day 5 acceptance tests — Platform registration & API-key authentication.

Run:  docker compose exec django pytest tests/test_platforms.py -v
"""
import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import CustomUser
from platforms.models import Platform, PlatformCredential
from platforms.services.key_service import generate_api_key, generate_webhook_secret, verify_api_key
from platforms.services.encryption import encrypt, decrypt
from platforms.authentication import PlatformAPIKeyAuthentication


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def admin_user(db):
    return CustomUser.objects.create_superuser(
        email="admin@test.com",
        username="admin",
        password="AdminPass!99",
    )


@pytest.fixture
def admin_token(api, admin_user):
    resp = api.post(reverse("token_obtain"), {"email": admin_user.email, "password": "AdminPass!99"})
    return resp.data["access"]


@pytest.fixture
def platform_with_cred(db):
    """A platform with one valid credential in the DB."""
    platform = Platform.objects.create(name="Test Market", slug="test-market")
    raw_key, hashed = generate_api_key()
    raw_secret, encrypted = generate_webhook_secret()
    cred = PlatformCredential.objects.create(
        platform=platform,
        key_prefix=raw_key[:13],
        hashed_key=hashed,
        encrypted_webhook_secret=encrypted,
        webhook_secret_prefix=raw_secret[:12],
    )
    return platform, cred, raw_key, raw_secret


# ---------------------------------------------------------------------------
# Key generation unit tests
# ---------------------------------------------------------------------------

def test_api_key_format():
    raw, digest = generate_api_key()
    assert raw.startswith("ims_live_")
    # 9 (prefix) + 43 (base64url) = 52 total chars
    assert len(raw) == 52
    assert len(digest) == 64        # SHA-256 hex = 64 chars


def test_webhook_secret_format():
    raw, encrypted = generate_webhook_secret()
    assert raw.startswith("ims_whs_")
    assert len(raw) == 51           # 8 + 43
    assert raw not in encrypted     # must be encrypted, not plaintext


def test_verify_api_key_roundtrip():
    raw, digest = generate_api_key()
    assert verify_api_key(raw, digest) is True
    assert verify_api_key("ims_live_wrong", digest) is False


# ---------------------------------------------------------------------------
# Encryption unit tests
# ---------------------------------------------------------------------------

def test_encrypt_decrypt_roundtrip():
    secret = "ims_whs_SuperSecretValue"
    token = encrypt(secret)
    assert token != secret
    assert decrypt(token) == secret


# ---------------------------------------------------------------------------
# Platform registration endpoint
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_create_platform_admin_only(api, admin_token):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api.post("/api/v1/platforms/", {"name": "New Market", "slug": "new-market"})
    assert resp.status_code == status.HTTP_201_CREATED
    data = resp.json()
    assert "credential" in data
    assert "raw_api_key" in data["credential"]
    assert "raw_webhook_secret" in data["credential"]
    # Raw keys shown once only — after this response they are gone.
    assert data["credential"]["raw_api_key"].startswith("ims_live_")
    assert data["credential"]["raw_webhook_secret"].startswith("ims_whs_")


@pytest.mark.django_db
def test_create_platform_requires_admin(api):
    resp = api.post("/api/v1/platforms/", {"name": "X", "slug": "x"})
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_list_platforms_no_raw_keys(api, admin_token, platform_with_cred):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api.get("/api/v1/platforms/")
    assert resp.status_code == status.HTTP_200_OK
    # Credential data must NOT appear in platform list (different endpoint).
    text = str(resp.json())
    assert "raw_api_key" not in text
    assert "raw_webhook_secret" not in text
    assert "encrypted_webhook_secret" not in text


# ---------------------------------------------------------------------------
# Platform API-key authentication
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_platform_key_authenticates(api, platform_with_cred):
    platform, cred, raw_key, _ = platform_with_cred
    # Health endpoint requires no auth — use a hypothetical protected endpoint.
    # For now, verify the authentication class resolves the principal correctly.
    request = api.get("/api/v1/health/", HTTP_X_API_KEY=raw_key).wsgi_request
    request.META["HTTP_X_API_KEY"] = raw_key

    from rest_framework.request import Request as DRFRequest
    from rest_framework.parsers import JSONParser
    drf_request = DRFRequest(request, parsers=[JSONParser()])

    auth = PlatformAPIKeyAuthentication()
    result = auth.authenticate(drf_request)
    assert result is not None
    principal, returned_cred = result
    assert principal.is_authenticated is True
    assert principal.platform_id == platform.id


@pytest.mark.django_db
def test_revoked_key_rejected(api, platform_with_cred):
    platform, cred, raw_key, _ = platform_with_cred
    cred.revoke()

    request = api.get("/api/v1/health/", HTTP_X_API_KEY=raw_key).wsgi_request
    request.META["HTTP_X_API_KEY"] = raw_key

    from rest_framework.request import Request as DRFRequest
    from rest_framework.parsers import JSONParser
    from rest_framework.exceptions import AuthenticationFailed

    drf_request = DRFRequest(request, parsers=[JSONParser()])
    auth = PlatformAPIKeyAuthentication()
    with pytest.raises(AuthenticationFailed):
        auth.authenticate(drf_request)


@pytest.mark.django_db
def test_encrypted_secret_stored_as_ciphertext(platform_with_cred):
    """Direct DB inspection must show ciphertext, not plaintext."""
    _, cred, _, raw_secret = platform_with_cred
    assert cred.encrypted_webhook_secret != raw_secret
    # Decrypting must recover the original.
    assert cred.get_webhook_secret() == raw_secret


# ---------------------------------------------------------------------------
# Revoke endpoint
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_revoke_credential(api, admin_token, platform_with_cred):
    platform, cred, _, _ = platform_with_cred
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    url = f"/api/v1/platforms/{platform.id}/credentials/{cred.id}/revoke/"
    resp = api.post(url)
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["is_revoked"] is True

    # Revoking again returns 409.
    resp2 = api.post(url)
    assert resp2.status_code == status.HTTP_409_CONFLICT


@pytest.mark.django_db
def test_webhook_url_must_be_https(api, admin_token):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api.post("/api/v1/platforms/", {
        "name": "Bad Webhook Market",
        "slug": "bad-webhook",
        "webhook_url": "http://insecure.example.com/hook",
    })
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
