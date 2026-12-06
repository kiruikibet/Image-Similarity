"""WSGI entrypoint for Gunicorn (docs/project-plan.md Day 3)."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

application = get_wsgi_application()
