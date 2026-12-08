"""Platform serializers (docs/api-specification.md §6.2)."""

from rest_framework import serializers

from .models import Platform, PlatformCredential


class PlatformCredentialPublicSerializer(serializers.ModelSerializer):
    """Safe read-only view — never exposes the raw key or decrypted secret."""

    class Meta:
        model = PlatformCredential
        fields = ["id", "key_prefix", "webhook_secret_prefix", "is_revoked", "created_at", "revoked_at"]
        read_only_fields = fields


class PlatformSerializer(serializers.ModelSerializer):

    class Meta:
        model = Platform
        fields = ["id", "name", "slug", "webhook_url", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_webhook_url(self, value):
        """Block non-HTTPS webhook URLs at registration time (SSRF protection)."""
        if value and not value.startswith("https://"):
            raise serializers.ValidationError(
                "Webhook URL must use HTTPS. http:// is not permitted."
            )
        return value


class PlatformCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model = Platform
        fields = ["name", "slug", "webhook_url"]

    def validate_webhook_url(self, value):
        if value and not value.startswith("https://"):
            raise serializers.ValidationError("Webhook URL must use HTTPS.")
        return value
