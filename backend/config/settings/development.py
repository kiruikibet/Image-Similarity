"""Development settings — HTTP dev profile (docs/architecture.md §14.3)."""
from .base import *  # noqa: F403

DEBUG = True

# Vite dev server and any local host.
ALLOWED_HOSTS = ["*"]

# Secure cookies are impossible on http://localhost in some browsers
# (Safari); the dev profile keeps them off (docs/architecture.md §14.3).
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
