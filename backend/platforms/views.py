"""Platform management API views (docs/api-specification.md §6.2, §6.3)."""

from django.utils.text import slugify
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin
from .models import Platform, PlatformCredential
from .serializers import (
    PlatformCreateSerializer,
    PlatformCredentialPublicSerializer,
    PlatformSerializer,
)
from .services.key_service import (
    generate_api_key,
    generate_webhook_secret,
)


class PlatformListCreateView(APIView):
    """
    GET  /api/v1/platforms/  — list all platforms (admin only)
    POST /api/v1/platforms/  — register a new platform (admin only)
    """

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        qs = Platform.objects.all().order_by("name")
        status_filter = request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        serializer = PlatformSerializer(qs, many=True)
        return Response({"count": qs.count(), "results": serializer.data})

    def post(self, request):
        serializer = PlatformCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Auto-generate slug if omitted.
        slug = serializer.validated_data.get("slug") or slugify(
            serializer.validated_data["name"]
        )
        platform = serializer.save(slug=slug)

        # Generate credential: API key + webhook secret.
        raw_api_key, hashed_key = generate_api_key()
        raw_webhook_secret, encrypted_secret = generate_webhook_secret()

        credential = PlatformCredential.objects.create(
            platform=platform,
            key_prefix=raw_api_key[:13],
            hashed_key=hashed_key,
            encrypted_webhook_secret=encrypted_secret,
            webhook_secret_prefix=raw_webhook_secret[:12],
        )

        return Response(
            {
                "id": str(platform.id),
                "name": platform.name,
                "slug": platform.slug,
                "status": platform.status,
                "created_at": platform.created_at,
                "credential": {
                    "id": str(credential.id),
                    "key_prefix": credential.key_prefix,
                    "raw_api_key": raw_api_key,
                    "webhook_secret_prefix": credential.webhook_secret_prefix,
                    "raw_webhook_secret": raw_webhook_secret,
                    "note": "Store both values securely. Neither will be shown again.",
                },
            },
            status=status.HTTP_201_CREATED,
        )


class PlatformDetailView(APIView):
    """
    GET   /api/v1/platforms/{platform_id}/  — retrieve
    PATCH /api/v1/platforms/{platform_id}/  — update status or webhook URL
    """

    permission_classes = [IsAuthenticated, IsAdmin]

    def _get_platform(self, pk):
        try:
            return Platform.objects.get(pk=pk)
        except Platform.DoesNotExist:
            return None

    def get(self, request, platform_id):
        platform = self._get_platform(platform_id)
        if not platform:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(PlatformSerializer(platform).data)

    def patch(self, request, platform_id):
        platform = self._get_platform(platform_id)
        if not platform:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = PlatformSerializer(platform, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class CredentialListCreateView(APIView):
    """
    GET  /api/v1/platforms/{platform_id}/credentials/  — list (no raw keys)
    POST /api/v1/platforms/{platform_id}/credentials/  — generate new credential
    """

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request, platform_id):
        try:
            platform = Platform.objects.get(pk=platform_id)
        except Platform.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        creds = platform.credentials.all().order_by("-created_at")
        serializer = PlatformCredentialPublicSerializer(creds, many=True)
        return Response({"count": creds.count(), "results": serializer.data})

    def post(self, request, platform_id):
        try:
            platform = Platform.objects.get(pk=platform_id)
        except Platform.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        raw_api_key, hashed_key = generate_api_key()
        raw_webhook_secret, encrypted_secret = generate_webhook_secret()

        credential = PlatformCredential.objects.create(
            platform=platform,
            key_prefix=raw_api_key[:13],
            hashed_key=hashed_key,
            encrypted_webhook_secret=encrypted_secret,
            webhook_secret_prefix=raw_webhook_secret[:12],
        )

        return Response(
            {
                "id": str(credential.id),
                "key_prefix": credential.key_prefix,
                "raw_api_key": raw_api_key,
                "webhook_secret_prefix": credential.webhook_secret_prefix,
                "raw_webhook_secret": raw_webhook_secret,
                "created_at": credential.created_at,
                "note": "Store both values securely. Neither will be shown again.",
            },
            status=status.HTTP_201_CREATED,
        )


class CredentialRevokeView(APIView):
    """POST /api/v1/platforms/{platform_id}/credentials/{credential_id}/revoke/"""

    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, platform_id, credential_id):
        try:
            credential = PlatformCredential.objects.get(
                pk=credential_id, platform_id=platform_id
            )
        except PlatformCredential.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        if credential.is_revoked:
            return Response(
                {"detail": "Credential is already revoked."},
                status=status.HTTP_409_CONFLICT,
            )

        credential.revoke()
        return Response(
            {
                "id": str(credential.id),
                "is_revoked": True,
                "revoked_at": credential.revoked_at,
            }
        )
