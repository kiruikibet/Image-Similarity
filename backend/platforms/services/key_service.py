"""Platform credential generation (docs/api-specification.md §2.2, §7.1).

Generates two secrets per credential:
  1. API key      (ims_live_ prefix) — authenticated against HMAC-SHA256 digest
  2. Webhook secret (ims_whs_ prefix) — stored encrypted at rest

Security properties:
  - 32 random bytes (256 bits) of entropy per secret.
  - Only the HMAC digest of the API key is stored; raw key shown once.
  - Webhook secret stored via Fernet encryption; raw shown once.
  - Constant-time lookup: query by hashed_key index, no secret comparison loop.
"""

import base64
import hashlib
import hmac
import os
import secrets

API_KEY_PREFIX = "ims_live_"
WEBHOOK_SECRET_PREFIX = "ims_whs_"


def _random_key(prefix: str) -> str:
    """Generate a URL-safe base64 key with the given prefix (43 chars after prefix)."""
    raw = secrets.token_bytes(32)
    return prefix + base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def generate_api_key() -> tuple[str, str]:
    """Return (raw_key, hashed_key).

    raw_key   — full key shown to the platform once.
    hashed_key — HMAC-SHA256 digest stored in the database.
    """
    raw = _random_key(API_KEY_PREFIX)
    digest = _hmac_digest(raw)
    return raw, digest


def generate_webhook_secret() -> tuple[str, str]:
    """Return (raw_secret, encrypted_secret).

    raw_secret        — full secret shown once at creation / rotation.
    encrypted_secret  — Fernet-encrypted value stored in the DB.
    """
    from .encryption import encrypt

    raw = _random_key(WEBHOOK_SECRET_PREFIX)
    return raw, encrypt(raw)


def _hmac_digest(raw_key: str) -> str:
    """HMAC-SHA256 digest of the raw API key using API_KEY_HMAC_SECRET."""
    secret = os.environ.get("API_KEY_HMAC_SECRET", "")
    if not secret:
        raise RuntimeError("API_KEY_HMAC_SECRET env var is not set.")
    return hmac.new(secret.encode(), raw_key.encode(), hashlib.sha256).hexdigest()


def verify_api_key(raw_key: str, stored_digest: str) -> bool:
    """Constant-time comparison of a submitted key against a stored digest."""
    computed = _hmac_digest(raw_key)
    return hmac.compare_digest(computed, stored_digest)
