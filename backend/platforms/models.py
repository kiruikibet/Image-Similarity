"""Platform and credential models (docs/database-schema.md §3.1, §3.2, §3.15)."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from common.models import UUIDModel


class Platform(UUIDModel):
    """A registered participating marketplace."""

    STATUS_ACTIVE = "ACTIVE"
    STATUS_SUSPENDED = "SUSPENDED"
    STATUS_INACTIVE = "INACTIVE"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_SUSPENDED, "Suspended"),
        (STATUS_INACTIVE, "Inactive"),
    ]

    name = models.CharField(max_length=150, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    webhook_url = models.URLField(max_length=500, blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "platforms"
        indexes = [models.Index(fields=["status"])]

    def __str__(self):
        return f"{self.name} ({self.status})"


class PlatformCredential(UUIDModel):
    """API key + webhook signing secret for one credential slot.

    API key   — stored as HMAC-SHA256 digest only.
    Webhook secret — stored Fernet-encrypted (decrypt on outbound signing).
    """

    platform = models.ForeignKey(
        Platform, on_delete=models.CASCADE, related_name="credentials"
    )
    # First 13 chars of the raw key (ims_live_ + 4 chars) for log identification.
    key_prefix = models.CharField(max_length=16)
    # HMAC-SHA256 hex digest; globally unique so lookups are O(1).
    hashed_key = models.CharField(max_length=128, unique=True)
    # Fernet-encrypted webhook signing secret.
    encrypted_webhook_secret = models.TextField(blank=True, null=True)
    # First 12 chars of raw webhook secret (ims_whs_ + 3 chars).
    webhook_secret_prefix = models.CharField(max_length=12, blank=True, null=True)
    # Previous secret retained for 24-hour rotation grace period.
    previous_encrypted_webhook_secret = models.TextField(blank=True, null=True)
    secret_rotated_at = models.DateTimeField(blank=True, null=True)

    is_revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "platform_credentials"
        indexes = [
            models.Index(fields=["platform"]),
            models.Index(fields=["is_revoked"]),
        ]

    def __str__(self):
        return f"{self.platform.slug} / {self.key_prefix}… ({'revoked' if self.is_revoked else 'active'})"

    def revoke(self):
        self.is_revoked = True
        self.revoked_at = timezone.now()
        self.save(update_fields=["is_revoked", "revoked_at"])

    def get_webhook_secret(self) -> str | None:
        """Decrypt and return the current webhook secret."""
        if not self.encrypted_webhook_secret:
            return None
        from .services.encryption import decrypt
        return decrypt(self.encrypted_webhook_secret)

    def rotate_webhook_secret(self, new_raw: str, new_encrypted: str, new_prefix: str):
        """Rotate to a new webhook secret, keeping the old one for the grace period."""
        self.previous_encrypted_webhook_secret = self.encrypted_webhook_secret
        self.secret_rotated_at = timezone.now()
        self.encrypted_webhook_secret = new_encrypted
        self.webhook_secret_prefix = new_prefix
        self.save(update_fields=[
            "encrypted_webhook_secret", "webhook_secret_prefix",
            "previous_encrypted_webhook_secret", "secret_rotated_at",
        ])


class ModeratorPlatformAssignment(UUIDModel):
    """Scopes a moderator to the platforms they may review.

    Partial unique constraint: a moderator can have only one active
    (revoked_at IS NULL) assignment per platform at a time.
    Historical (revoked) rows are kept for the audit trail.
    """

    ROLE_REVIEWER = "REVIEWER"
    ROLE_LEAD = "LEAD"
    ROLE_CHOICES = [
        (ROLE_REVIEWER, "Reviewer"),
        (ROLE_LEAD, "Lead"),
    ]

    moderator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="platform_assignments",
    )
    platform = models.ForeignKey(
        Platform,
        on_delete=models.CASCADE,
        related_name="moderator_assignments",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_REVIEWER)
    assigned_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "moderator_platform_assignments"
        # Partial unique: active assignments only (revoked_at IS NULL).
        # Django does not support partial constraints natively, so this is
        # enforced at the database level via a migration-added constraint.
        indexes = [
            models.Index(fields=["moderator", "platform"]),
        ]

    def __str__(self):
        status = "active" if self.revoked_at is None else "revoked"
        return f"{self.moderator} → {self.platform} ({status})"

    def revoke(self):
        self.revoked_at = timezone.now()
        self.save(update_fields=["revoked_at"])
