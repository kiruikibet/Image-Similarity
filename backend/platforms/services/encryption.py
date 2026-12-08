"""Field-level encryption for webhook secrets.

Uses cryptography.fernet with MultiFernet for key rotation.
Key is a Fernet key (44-char urlsafe-base64 of 32 bytes) stored in
FIELD_ENCRYPTION_KEY env var.

Generate a key:
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

docs/architecture.md §14.3 — FIELD_ENCRYPTION_KEY must be set before
running any migration that adds the encrypted_webhook_secret column.
"""

import os
from cryptography.fernet import Fernet, MultiFernet, InvalidToken


def _get_fernet() -> MultiFernet:
    raw = os.environ.get("FIELD_ENCRYPTION_KEY", "")
    if not raw:
        raise RuntimeError(
            "FIELD_ENCRYPTION_KEY is not set. "
            "Generate one with: python -c \"from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())\""
        )
    # Support comma-separated keys for rotation (first = current, rest = old).
    keys = [k.strip().encode() for k in raw.split(",") if k.strip()]
    return MultiFernet([Fernet(k) for k in keys])


def encrypt(plaintext: str) -> str:
    """Encrypt a string and return a base64-encoded ciphertext token."""
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    """Decrypt a ciphertext token and return the original string."""
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Could not decrypt webhook secret — key may have changed.") from exc
