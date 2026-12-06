"""Production settings — must satisfy `manage.py check --deploy`
(docs/project-plan.md Day 3 acceptance).
"""
from .base import *  # noqa: F403

DEBUG = False

# --- TLS / transport security
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- HSTS
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# --- Cookies
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# --- Content security
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

# Restrict admin paths behind the proxy only.
ALLOWED_HOSTS = [h for h in ALLOWED_HOSTS if h != "*"]
