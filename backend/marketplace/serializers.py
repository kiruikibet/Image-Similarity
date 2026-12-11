"""Marketplace serializers (docs/api-specification.md §6.4)."""

from rest_framework import serializers

from .models import Listing, Seller


class ListingSubmitSerializer(serializers.Serializer):
    """Validates the multipart/form-data payload for POST /api/v1/listings/.

    Images are validated separately in the view because DRF's ListField
    does not handle multi-file uploads from InMemoryUploadedFile directly.
    """

    external_id = serializers.CharField(max_length=150)
    seller_account_ref = serializers.CharField(max_length=150)
    seller_display_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(max_length=10000, required=False, allow_blank=True)
    price = serializers.DecimalField(max_digits=14, decimal_places=4, min_value="0.0001")
    currency = serializers.CharField(max_length=10, default="KES")
    category = serializers.CharField(max_length=100)
    # JSON string containing structured product attributes for CAP 1.
    attributes = serializers.JSONField(required=False, default=dict)
    listing_created_at = serializers.DateTimeField(required=False, allow_null=True)
    listing_updated_at = serializers.DateTimeField(required=False, allow_null=True)


class ListingResponseSerializer(serializers.ModelSerializer):
    """Minimal listing response for the 202 Accepted."""

    class Meta:
        model = Listing
        fields = ["id", "external_id", "status", "created_at"]
