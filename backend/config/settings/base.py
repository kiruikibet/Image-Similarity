"""Base settings (docs/project-plan.md Day 3, docs/architecture.md §14.3).

All values come from environment variables — no secrets in source.
"""
import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

# Local runs outside Docker read the repo .env; compose injects the same
# variables directly, where this is a harmless no-op.
load_dotenv(Path(__file__).resolve().parents[3] / ".env")

BASE_DIR = Path(__file__).resolve().parents[2]

SECRET_KEY = os.environ["SECRET_KEY"]  # required: fail fast when missing

DEBUG = os.environ.get("DEBUG", "False").lower() == "true"

ALLOWED_HOSTS = [
    h.strip() for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]

# ------------------------------------------------------------------ apps
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # project apps (docs/architecture.md §8.3)
    "common",
    "accounts",
    "platforms",
    "marketplace",
    "jobs",
    "fraud_engine",
    "moderation",
    "intelligence",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ------------------------------------------------------------------ database
DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("DATABASE_URL", "postgres://imgsim:imgsim@localhost:5432/imgsim"),
        conn_max_age=60,
    )
}

# UUID PKs come from the abstract UUIDModel (common.models) — DEFAULT_AUTO_FIELD
# must remain an AutoField subclass; a UUID here crashes startup
# (docs/database-schema.md §1).
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------ auth
# CustomUser must be declared before the first `migrate` run.
# This is set here on Day 4; the initial migration must be generated fresh.
AUTH_USER_MODEL = "accounts.CustomUser"

PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]

# ------------------------------------------------------------------ DRF / JWT
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "platforms.authentication.PlatformAPIKeyAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.CursorPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_RATES": {
        "anon": f"{os.environ.get('THROTTLE_ANON_PER_MIN', '20')}/minute",
        "user": f"{os.environ.get('THROTTLE_USER_PER_MIN', '120')}/minute",
        # PlatformKeyThrottle (Day 5) reads this rate.
        "platform": f"{os.environ.get('THROTTLE_PLATFORM_PER_MIN', '60')}/minute",
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=int(os.environ.get("JWT_ACCESS_TOKEN_LIFETIME_MINUTES", "15"))
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=int(os.environ.get("JWT_REFRESH_TOKEN_LIFETIME_DAYS", "7"))
    ),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    # Refresh cookies are HttpOnly; the API never returns them in JSON
    # (docs/api-specification.md §2.1).
}

# ------------------------------------------------------------------ Celery
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

# Three-queue layout: the index_write queue is consumed ONLY by the
# single-writer service (docs/architecture.md §13.2).
CELERY_TASK_QUEUES = {
    "ai_processing": {"exchange": "ai_processing", "routing_key": "ai_processing"},
    "index_write": {"exchange": "index_write", "routing_key": "index_write"},
    "maintenance": {"exchange": "maintenance", "routing_key": "maintenance"},
}
CELERY_TASK_DEFAULT_QUEUE = "maintenance"
CELERY_TASK_ROUTES = {
    "fraud_engine.tasks.run_analysis_task": {"queue": "ai_processing"},
    "fraud_engine.tasks.index_add_task": {"queue": "index_write"},
}

# Late acks: a task lost to a crashed worker is re-delivered instead of
# dropped (docs/architecture.md §8.7). Tasks must therefore be idempotent.
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True

CELERY_TIMEZONE = "UTC"

# ------------------------------------------------------------------ storage
MINIO_ENDPOINT = os.environ.get("MINIO_ENDPOINT", "localhost:9000")
MINIO_PUBLIC_ENDPOINT = os.environ.get("MINIO_PUBLIC_ENDPOINT", "localhost:9000")
MINIO_BUCKET_NAME = os.environ.get("MINIO_BUCKET_NAME", "imgsim-media")

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "endpoint_url": f"http://{MINIO_ENDPOINT}",
            "access_key": os.environ.get("MINIO_ACCESS_KEY", "imgsim"),
            "secret_key": os.environ.get("MINIO_SECRET_KEY", ""),
            "bucket_name": MINIO_BUCKET_NAME,
            # Pre-signed URLs must use the browser-reachable host.
            "custom_domain": MINIO_PUBLIC_ENDPOINT,
            "file_overwrite": False,
        },
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"

# ------------------------------------------------------------------ uploads
# 10 images x 10 MB each: multipart file parts stream to temp files, but the
# non-file form data plus a safety margin still needs headroom.
DATA_UPLOAD_MAX_MEMORY_SIZE = 16 * 1024 * 1024

# ------------------------------------------------------------------ CORS
CORS_ALLOWED_ORIGINS = [
    o.strip() for o in os.environ.get(
        "CORS_TRUSTED_ORIGINS", "http://localhost:5173,http://localhost"
    ).split(",") if o.strip()
]
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "False").lower() == "true"
CORS_ALLOW_CREDENTIALS = True
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
