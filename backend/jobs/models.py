"""AnalysisJob, ModelVersion, FaissIndexState.

docs/database-schema.md §3.7, §3.12, §3.14
"""

import uuid
from django.db import models

from common.models import UUIDModel


class ModelVersion(UUIDModel):
    """Registry of AI model and risk configuration versions.

    Exactly one row should have is_active=True at any time.
    Managed via: python manage.py activate_model_version <name>

    risk_weights keys (six-capability design, docs/capabilities.md §9.2):
        description_verification: 0.30
        image_similarity:         0.20
        product_identification:   0.15
        seller_behaviour:         0.15
        forensics:                0.10
        shared_intelligence:      0.10

    thresholds keys (calibrated on calibration split, docs/evaluation-metrics.md §4):
        tau_phash, tau_intel, theta_lo, c_hi, c_lo,
        tau_risk, tau_hold, tau_velocity, tau_price
    """

    name = models.CharField(max_length=100, unique=True)
    # Object storage key for the model weights bundle (optional).
    weights_key = models.CharField(max_length=300, blank=True, null=True)
    risk_weights = models.JSONField(default=dict)
    thresholds = models.JSONField(default=dict)
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "model_versions"
        indexes = [models.Index(fields=["is_active"])]

    def __str__(self):
        return f"{self.name} ({'active' if self.is_active else 'inactive'})"


class AnalysisJob(UUIDModel):
    """Tracks the lifecycle of a background AI analysis task.

    Status transitions:
      QUEUED → PROCESSING → COMPLETED
                          → FAILED
      QUEUED → CANCELLED
    """

    STATUS_QUEUED = "QUEUED"
    STATUS_PROCESSING = "PROCESSING"
    STATUS_COMPLETED = "COMPLETED"
    STATUS_FAILED = "FAILED"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (STATUS_QUEUED, "Queued"),
        (STATUS_PROCESSING, "Processing"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    # Lazy import to avoid circular import between jobs → marketplace.
    listing = models.ForeignKey(
        "marketplace.Listing",
        on_delete=models.CASCADE,
        related_name="jobs",
    )
    model_version = models.ForeignKey(
        ModelVersion,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="jobs",
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_QUEUED
    )
    # Celery task UUID — used for direct status lookup and idempotency.
    celery_task_id = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    queued_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(blank=True, null=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    # Serialised exception info on FAILED jobs.
    error_detail = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "analysis_jobs"
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["listing", "status"]),
        ]

    def __str__(self):
        return f"Job {self.id} [{self.status}] for listing {self.listing_id}"


# Sentinel UUID for the single FaissIndexState row.
FAISS_STATE_SENTINEL_UUID = uuid.UUID("00000000-0000-0000-0000-000000000001")


class FaissIndexState(UUIDModel):
    """Single-row state table that coordinates the FAISS single-writer.

    docs/architecture.md §13 — only the celery-index-writer service ever
    mutates this row or the faiss_resnet.bin file.

    vector_count is a monotonic counter — the next available FAISS ID.
    It never decreases, even after vector deletion.
    """

    index_file_key = models.CharField(
        max_length=300,
        default="/data/faiss/faiss_resnet.bin",
    )
    # Monotonic counter: the NEXT integer ID to assign in add_with_ids().
    vector_count = models.BigIntegerField(default=0)
    dimension = models.IntegerField(default=2048)
    index_type = models.CharField(
        max_length=50, default="IndexIDMap2(IndexFlatIP(2048))"
    )
    checksum = models.CharField(max_length=64, blank=True, null=True)
    last_rebuilt_at = models.DateTimeField(blank=True, null=True)
    last_updated_at = models.DateTimeField(auto_now=True)
    # Write lock — held only during add_with_ids + save (seconds at most).
    is_locked = models.BooleanField(default=False, db_index=True)
    locked_by_task_id = models.CharField(max_length=50, blank=True, null=True)
    locked_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "faiss_index_state"

    def __str__(self):
        return f"FaissIndexState: {self.vector_count} vectors, locked={self.is_locked}"
