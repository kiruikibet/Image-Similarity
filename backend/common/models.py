"""Shared abstract models (docs/database-schema.md §1).

Every domain model inherits UUIDModel for a UUID primary key.
DEFAULT_AUTO_FIELD stays BigAutoField — this base is the sanctioned way
to get UUID PKs (a UUID DEFAULT_AUTO_FIELD crashes Django startup).
"""
import uuid

from django.db import models


class UUIDModel(models.Model):
    """Abstract base providing a UUID primary key for domain entities."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True
