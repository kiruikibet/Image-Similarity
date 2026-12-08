"""Celery application (docs/architecture.md §8.6, §13.2).

Queue layout (all three queues + their workers):
  ai_processing — celery-worker container (concurrency=4)
                  handles: run_analysis_task, dispatch_webhook_task, etc.
  index_write   — celery-index-writer container (concurrency=1)
                  SOLE writer of faiss_resnet.bin and embedding_faiss_id.
  maintenance   — celery-worker container
                  handles: Beat-scheduled tasks (purge, reconcile, health).
"""

import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

app = Celery("imgsim")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# ---------------------------------------------------------------------------
# Periodic task schedule (Celery Beat)
# ---------------------------------------------------------------------------
app.conf.beat_schedule = {
    # One-year image deletion: runs daily at 02:00 UTC.
    "purge-expired-images-daily": {
        "task": "fraud_engine.tasks.purge_expired_images",
        "schedule": crontab(hour=2, minute=0),
        "options": {"queue": "maintenance"},
    },
    # FAISS DB ↔ index reconciliation: hourly.
    "reconcile-faiss-index-hourly": {
        "task": "fraud_engine.tasks.reconcile_faiss_index",
        "schedule": crontab(minute=0),
        "options": {"queue": "maintenance"},
    },
    # Stale lock detection: every 5 minutes.
    "detect-stale-faiss-lock": {
        "task": "fraud_engine.tasks.detect_stale_faiss_lock",
        "schedule": crontab(minute="*/5"),
        "options": {"queue": "maintenance"},
    },
    # Worker liveness probe: every 60 seconds.
    "health-check": {
        "task": "config.celery.health_check_task",
        "schedule": 60.0,
        "options": {"queue": "maintenance"},
    },
    # Webhook delivery retry sweep: every 30 seconds.
    "retry-failed-webhooks": {
        "task": "platforms.tasks.retry_failed_webhooks",
        "schedule": 30.0,
        "options": {"queue": "maintenance"},
    },
}

app.conf.beat_schedule_filename = "/data/celery/celerybeat-schedule"


@app.task(bind=True)
def health_check_task(self):
    """Beat-driven liveness probe for worker monitoring (docs/architecture.md §14.4)."""
    return {"status": "ok", "hostname": self.request.hostname}
