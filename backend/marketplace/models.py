"""Marketplace models — Seller, Listing, ListingImage.

docs/database-schema.md §3.4, §3.5, §3.6
"""

import uuid
from django.db import models
from django.utils import timezone

from common.models import UUIDModel
from platforms.models import Platform


class Seller(UUIDModel):
    """A seller account scoped to exactly one platform.

    The same real-world merchant on two platforms is represented as two
    separate Seller rows — their account_refs only need to be unique within
    their own platform (UNIQUE(platform_id, account_ref)).
    """

    platform = models.ForeignKey(
        Platform,
        on_delete=models.RESTRICT,   # never silently delete a platform with sellers
        related_name="sellers",
    )
    # Platform-local merchant identifier (e.g. "merchant_49" or WC user ID).
    account_ref = models.CharField(max_length=150)
    # Optional display name for moderator UI — no email or PII stored here.
    display_name = models.CharField(max_length=255, blank=True, null=True)
    trust_score = models.DecimalField(
        max_digits=4, decimal_places=3, default="1.000"
    )
    # Soft-delete status for KDPA erasure (docs/database-schema.md §9).
    STATUS_ACTIVE = "ACTIVE"
    STATUS_ERASED = "ERASED"
    STATUS_CHOICES = [(STATUS_ACTIVE, "Active"), (STATUS_ERASED, "Erased")]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)

    registered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sellers"
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "account_ref"],
                name="uq_seller_platform_account_ref",
            ),
            models.CheckConstraint(
                condition=models.Q(trust_score__gte=0) & models.Q(trust_score__lte=1),
                name="chk_seller_trust_score_range",
            ),
        ]
        indexes = [
            models.Index(fields=["platform"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.account_ref} @ {self.platform.slug}"


class Listing(UUIDModel):
    """A product listing submitted by a seller for fraud screening."""

    STATUS_PENDING = "PENDING"
    STATUS_PROCESSING = "PROCESSING"
    STATUS_ASSESSED = "ASSESSED"
    STATUS_FLAGGED = "FLAGGED"
    STATUS_APPROVED = "APPROVED"
    STATUS_REJECTED = "REJECTED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_PROCESSING, "Processing"),
        (STATUS_ASSESSED, "Assessed"),
        (STATUS_FLAGGED, "Flagged"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    seller = models.ForeignKey(
        Seller,
        on_delete=models.RESTRICT,
        related_name="listings",
    )
    # Platform-local product ID — unique per seller, NOT globally.
    external_id = models.CharField(max_length=150)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=4)
    currency = models.CharField(max_length=10, default="KES")
    category = models.CharField(max_length=100)
    # Structured product attributes for CAP 1 description verification.
    # e.g. {"brand": "Samsung", "condition": "Brand New", "colour": "Black"}
    attributes = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "listings"
        constraints = [
            # external_id is unique per seller — same ID on a different seller / platform is OK.
            models.UniqueConstraint(
                fields=["seller", "external_id"],
                name="uq_listing_seller_external_id",
            ),
            models.CheckConstraint(
                condition=models.Q(price__gt=0),
                name="chk_listing_price_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["category"]),
            models.Index(fields=["external_id"]),
            # Seller velocity queries: count listings per seller in a time window.
            models.Index(fields=["seller", "created_at"]),
        ]

    def __str__(self):
        return f"{self.external_id} — {self.title[:40]}"


class ListingImage(UUIDModel):
    """A product image associated with a listing.

    Stores the MinIO/S3 object key (never a URL or original filename).
    Fingerprint columns (phash, dhash, embedding_faiss_id) are NULL at upload
    time and populated by the Celery analysis worker.

    One-year retention (docs/capabilities.md §11):
      expires_at         — computed by DB as uploaded_at + 1 year.
      storage_deleted_at — set by purge_expired_images task when file is confirmed deleted.
      deletion_verified  — set True after S3 deletion is confirmed.
      deletion_failed_count — incremented on each failed attempt; alert at ≥ 7.
    """

    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="images",
    )
    # MinIO/S3 object key — e.g. "images/{listing_uuid}/{n}_{uuid}.jpg"
    object_key = models.CharField(max_length=300)
    sort_order = models.SmallIntegerField(default=0)

    # Fingerprints — set by worker after analysis.
    phash = models.CharField(max_length=16, blank=True, null=True, db_index=True)
    dhash = models.CharField(max_length=16, blank=True, null=True, db_index=True)
    # FAISS integer ID: explicitly assigned by IndexIDMap2.add_with_ids().
    # UNIQUE so two images cannot map to the same FAISS vector slot.
    embedding_faiss_id = models.BigIntegerField(
        blank=True, null=True, unique=True, db_index=True
    )
    # CLIP embedding stored as a serialised numpy blob in object storage.
    clip_embedding_ref = models.CharField(max_length=300, blank=True, null=True)

    uploaded_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(blank=True, null=True)

    # --- One-year retention columns (docs/capabilities.md §11) ---
    # expires_at is populated by the application on save (no DB-generated column
    # support across all Django backends, so we set it in save()).
    expires_at = models.DateTimeField(blank=True, null=True, db_index=True)
    storage_deleted_at = models.DateTimeField(blank=True, null=True)
    deletion_verified = models.BooleanField(default=False)
    deletion_failed_count = models.SmallIntegerField(default=0)

    class Meta:
        db_table = "listing_images"
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "sort_order"],
                name="uq_listing_image_sort_order",
            ),
        ]
        indexes = [
            models.Index(fields=["listing"]),
            models.Index(fields=["expires_at"]),
            # Find overdue deletions quickly.
            models.Index(fields=["storage_deleted_at", "expires_at"]),
        ]

    def save(self, *args, **kwargs):
        # Compute expires_at on first save (uploaded_at is set by auto_now_add,
        # so we calculate it here on initial creation).
        if not self.expires_at and self.uploaded_at:
            from datetime import timedelta
            self.expires_at = self.uploaded_at + timedelta(days=365)
        elif not self.expires_at and not self.pk:
            # Pre-compute for brand-new unsaved instances before auto_now_add fires.
            from datetime import timedelta
            self.expires_at = timezone.now() + timedelta(days=365)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Image {self.sort_order} of {self.listing_id}"

    @property
    def is_original_deleted(self):
        return self.storage_deleted_at is not None
