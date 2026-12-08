"""Webhook outbound signing (docs/api-specification.md §7.3).

Signs delivery payloads with the platform's decrypted webhook secret.
Signatures are computed fresh on every dispatch attempt — never stored.

SSRF protections (§7.5) are applied before each HTTP request:
  - Private IP ranges blocked.
  - Only HTTPS allowed.
  - No redirect following.
  - 5-second timeout.
  - DNS resolved and pinned to the validated IP for the connection.
"""

import hashlib
import hmac
import ipaddress
import socket
import time
from urllib.parse import urlparse


# Private, loopback, link-local, and other reserved ranges that must
# never receive webhook deliveries (SSRF protection).
_BLOCKED_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
]


class SSRFBlockedError(ValueError):
    """Raised when a webhook URL resolves to a private/reserved IP."""


class InsecureSchemeError(ValueError):
    """Raised when a webhook URL does not use HTTPS."""


def validate_webhook_url(url: str) -> str:
    """Validate a webhook URL for SSRF safety.

    Returns the resolved IP as a string (to be used for connection pinning).
    Raises SSRFBlockedError or InsecureSchemeError on failure.
    """
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise InsecureSchemeError(
            f"Webhook URL must use HTTPS; got '{parsed.scheme}'."
        )

    hostname = parsed.hostname
    try:
        # Resolve at validation time and pin the resolved IP.
        resolved_ip = socket.gethostbyname(hostname)
    except socket.gaierror as exc:
        raise SSRFBlockedError(f"DNS resolution failed for '{hostname}': {exc}") from exc

    ip_obj = ipaddress.ip_address(resolved_ip)
    for network in _BLOCKED_NETWORKS:
        if ip_obj in network:
            raise SSRFBlockedError(
                f"Webhook URL resolves to a blocked IP: {resolved_ip}"
            )
    return resolved_ip


def build_signature(raw_body: bytes, webhook_secret: str) -> tuple[str, str]:
    """Return (timestamp_str, signature_header_value) for a payload.

    signed_payload = timestamp + "." + raw_body
    signature = HMAC-SHA256(webhook_secret, signed_payload)
    """
    timestamp = str(int(time.time()))
    signed = f"{timestamp}.{raw_body.decode('utf-8')}"
    sig = hmac.new(
        webhook_secret.encode(),
        signed.encode(),
        hashlib.sha256,
    ).hexdigest()
    return timestamp, f"sha256={sig}"
