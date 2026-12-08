"""Celery tasks for the fraud detection pipeline.

Queue routing (docs/architecture.md §13.2):
  run_analysis_task  → ai_processing  (multi-worker)
  index_add_task     → index_write    (concurrency=1, single-writer)
  purge_expired_images → maintenance  (Celery Beat, daily)
  reconcile_faiss_index → maintenance (Celery Beat, hourly)
  detect_stale_faiss_lock → maintenance (Celery Beat, 5 min)
  health_check_task   → maintenance  (Celery Beat, periodic)
"""

import logging

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Analysis pipeline (skeleton — AI modules wired from Day 17 onwards)
# ---------------------------------------------------------------------------

@shared_task(bind=True, queue="ai_processing", max_retries=3)
def run_analysis_task(self, job_id: str):
    """Main AI analysis pipeline.

    Day 9 scaffold: sets PROCESSING → COMPLETED with no AI logic.
    AI modules are wired in from Day 17 (fingerprinting) onward.

    Idempotency: if the job is already COMPLETED or FAILED, exit immediately
    so a Celery re-delivery does not duplicate work.
    """
    from jobs.models import AnalysisJob

    try:
        job = AnalysisJob.objects.select_related("listing").get(id=job_id)
    except AnalysisJob.DoesNotExist:
        logger.error("run_analysis_task: AnalysisJob %s not found.", job_id)
        return

    # Idempotency guard.
    if job.status in (AnalysisJob.STATUS_COMPLETED, AnalysisJob.STATUS_FAILED):
        logger.info("run_analysis_task: job %s already terminal (%s).", job_id, job.status)
        return

    logger.info("run_analysis_task: starting job %s for listing %s", job_id, job.listing_id)
    job.status = AnalysisJob.STATUS_PROCESSING
    job.started_at = timezone.now()
    job.celery_task_id = self.request.id
    job.save(update_fields=["status", "started_at", "celery_task_id"])

    try:
        # --- AI pipeline steps are added here from Day 17 onward ---
        pass
    except Exception as exc:
        logger.exception("run_analysis_task: unhandled error in job %s", job_id)
        job.status = AnalysisJob.STATUS_FAILED
        job.completed_at = timezone.now()
        job.error_detail = {"exception": str(exc), "type": type(exc).__name__}
        job.save(update_fields=["status", "completed_at", "error_detail"])
        raise

    job.status = AnalysisJob.STATUS_COMPLETED
    job.completed_at = timezone.now()
    job.save(update_fields=["status", "completed_at"])
    logger.info("run_analysis_task: completed job %s", job_id)


@shared_task(bind=True, queue="index_write")
def index_add_task(self, image_id: str, vector_bytes: bytes):
    """Add a ResNet-50 embedding to the FAISS index (single-writer queue).

    Implemented from Day 15 (FAISS vector store service).
    Placeholder until then.
    """
    logger.info("index_add_task: placeholder — image %s", image_id)


# ---------------------------------------------------------------------------
# One-year original image deletion (docs/capabilities.md §11)
# ---------------------------------------------------------------------------

@shared_task(queue="maintenance")
def purge_expired_images():
    """Daily sweep: delete original images whose one-year retention has expired.

    For each expired ListingImage:
      1. Delete the binary from object storage (MinIO/SeaweedFS).
      2. Set storage_deleted_at and deletion_verified = True on success.
      3. On failure increment deletion_failed_count; alert at >= 7 failures.

    After deletion, fingerprints (phash, dhash) and embeddings
    (embedding_faiss_id, clip_embedding_ref) are retained — they are small
    extracted artefacts, not copies of the original image.
    """
    from marketplace.models import ListingImage
    from django.core.files.storage import default_storage

    now = timezone.now()
    # Images past their expiry date that have not yet been confirmed deleted.
    expired = ListingImage.objects.filter(
        expires_at__lte=now,
        storage_deleted_at__isnull=True,
    )

    deleted = 0
    failed = 0
    alert_threshold = 7

    for image in expired:
        if not image.object_key:
            # Key already gone — mark as deleted with no storage action.
            image.storage_deleted_at = now
            image.deletion_verified = True
            image.save(update_fields=["storage_deleted_at", "deletion_verified"])
            deleted += 1
            continue

        try:
            if default_storage.exists(image.object_key):
                default_storage.delete(image.object_key)
            image.storage_deleted_at = now
            image.deletion_verified = True
            image.save(update_fields=["storage_deleted_at", "deletion_verified"])
            deleted += 1
            logger.info("purge_expired_images: deleted %s", image.object_key)
        except Exception as exc:
            image.deletion_failed_count += 1
            image.save(update_fields=["deletion_failed_count"])
            failed += 1
            logger.error(
                "purge_expired_images: failed to delete %s (attempt %d): %s",
                image.object_key,
                image.deletion_failed_count,
                exc,
            )
            # Critical alert after too many failures.
            if image.deletion_failed_count >= alert_threshold:
                logger.critical(
                    "ALERT: image %s has failed deletion %d times. "
                    "Manual intervention required.",
                    image.id,
                    image.deletion_failed_count,
                )

    logger.info(
        "purge_expired_images: completed — deleted=%d failed=%d", deleted, failed
    )
    return {"deleted": deleted, "failed": failed}


# ---------------------------------------------------------------------------
# FAISS maintenance (stubs — implemented from Day 15 onward)
# ---------------------------------------------------------------------------

@shared_task(queue="maintenance")
def reconcile_faiss_index():
    """Hourly: repair DB ↔ FAISS discrepancies.

    Implemented in Day 15 (FAISS vector store service).
    """
    logger.info("reconcile_faiss_index: placeholder")


@shared_task(queue="maintenance")
def detect_stale_faiss_lock():
    """Every 5 min: release stale write locks held longer than 10 minutes.

    Implemented in Day 15.
    """
    from jobs.models import FaissIndexState
    import datetime

    stale_threshold = timezone.now() - datetime.timedelta(minutes=10)
    stale = FaissIndexState.objects.filter(
        is_locked=True,
        locked_at__lt=stale_threshold,
    )
    for state in stale:
        logger.warning(
            "detect_stale_faiss_lock: releasing stale lock held by task %s",
            state.locked_by_task_id,
        )
        state.is_locked = False
        state.locked_by_task_id = None
        state.locked_at = None
        state.save(update_fields=["is_locked", "locked_by_task_id", "locked_at"])
