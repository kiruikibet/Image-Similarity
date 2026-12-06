"""Celery application (docs/architecture.md §8.6, §13.2).

Queue layout:
  - ai_processing: multi-worker, all AI signal modules + webhooks
  - index_write:   single-writer (concurrency=1), sole owner of
                   faiss_resnet.bin mutations
  - maintenance:   beat-scheduled tasks (reconcile, sweeps, purges)
"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

app = Celery("imgsim")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


@app.task(bind=True)
def health_check_task(self):
    """Beat-driven liveness probe for worker monitoring (§14.4)."""
    return {"status": "ok", "hostname": self.request.hostname}
