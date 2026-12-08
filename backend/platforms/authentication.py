"""Platform API-key authentication (docs/api-specification.md §2.2).

PlatformAPIKeyAuthentication:
  - Extracts X-API-Key header.
  - Hashes it with HMAC-SHA256.
  - Looks up the credential by hashed_key (indexed, O(1)).
  - Returns a PlatformPrincipal (not a Django User) + credential.
  - Implements authenticate_header() so DRF returns 401, not 403.

PlatformPrincipal:
  - is_authenticated = True (passes DRF's IsAuthenticated check).
  - is_platform = True (distinguishes from JWT users in permission classes).
  - Carries platform_id and credential_id for per-platform data scoping.
"""

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .services.key_service import _hmac_digest
from .models import PlatformCredential


class PlatformPrincipal:
    """Lightweight principal representing an authenticated platform API key.

    Not a Django User — permission classes must check is_platform, not is_staff.
    """

    is_authenticated = True
    is_platform = True

    def __init__(self, platform_id, credential_id):
        self.platform_id = platform_id
        self.credential_id = credential_id
        # DRF sometimes reads user.pk for throttle keying.
        self.pk = str(credential_id)

    def __str__(self):
        return f"Platform({self.platform_id})"


class PlatformAPIKeyAuthentication(BaseAuthentication):

    def authenticate(self, request):
        raw_key = request.META.get("HTTP_X_API_KEY") or request.headers.get("X-API-Key")
        if not raw_key:
            # No key present — let the next authenticator try.
            return None

        try:
            digest = _hmac_digest(raw_key)
        except RuntimeError:
            raise AuthenticationFailed("Server misconfiguration: API_KEY_HMAC_SECRET not set.")

        try:
            credential = PlatformCredential.objects.select_related("platform").get(
                hashed_key=digest,
                is_revoked=False,
            )
        except PlatformCredential.DoesNotExist:
            raise AuthenticationFailed("Invalid or revoked API key.")

        principal = PlatformPrincipal(
            platform_id=credential.platform_id,
            credential_id=credential.id,
        )
        return principal, credential

    def authenticate_header(self, request):
        # Returning a non-empty string makes DRF emit 401 (not 403) when
        # authentication fails (docs/architecture.md §8.2).
        return "X-API-Key"
