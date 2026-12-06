# Import the Celery app so @shared_task decorators register and
# `celery -A config` resolves (docs/architecture.md §8.6).
from .celery import app as celery_app

__all__ = ("celery_app",)
