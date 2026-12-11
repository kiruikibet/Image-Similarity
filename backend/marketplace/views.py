"""Listing submission API (docs/project-plan.md Day 9).

POST /api/v1/listings/
  - Authenticated by Platform API key (X-API-Key).
  - Validates text fields and image files.
  - Upserts Seller (by platform_id + account_ref).
  - Creates Listing + ListingImage records.
  - Uploads images to object storage via ImageStorageService.
  - Checks duplicate-task idempotency before creating AnalysisJob.
  - Enqueues run_analysis_task.
  - Returns 202 Accepted with job_id and poll_url.
"""

import logging

from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from platforms.permissions import IsPlatform
from .models import Listing, ListingImage, Seller
from .serializers import ListingSubmitSerializer
from .services.storage_service import upload_image

logger = logging.getLogger(__name__)

# Allowed MIME types (validated by python-magic in production;
# for the Day 9 scaffold we trust the content-type header).
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024    # 10 MB
MAX_IMAGES = 10
MIN_IMAGES = 1


class ListingSubmitView(APIView):
    """POST /api/v1/listings/ — submit a listing for analysis."""

    permission_classes = [IsPlatform]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        platform_id = request.user.platform_id

        # --- Validate text fields ---
        serializer = ListingSubmitSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data

        # --- Validate images ---
        images = request.FILES.getlist("images")
        if len(images) < MIN_IMAGES:
            return Response(
                {"images": "At least one image is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(images) > MAX_IMAGES:
            return Response(
                {"images": f"Maximum {MAX_IMAGES} images per listing."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        for img in images:
            if img.size > MAX_IMAGE_SIZE:
                return Response(
                    {"images": f"'{img.name}' exceeds the 10 MB limit."},
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            # Basic MIME check; python-magic (magic bytes) is used from Day 11+.
            ct = getattr(img, "content_type", "") or ""
            if ct not in ALLOWED_MIME_TYPES:
                return Response(
                    {"images": f"Unsupported image type '{ct}'. Use JPEG, PNG or WebP."},
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        # --- Upsert Seller ---
        seller, _ = Seller.objects.get_or_create(
            platform_id=platform_id,
            account_ref=data["seller_account_ref"],
            defaults={"display_name": data.get("seller_display_name", "")},
        )

        # --- Conflict check: same external_id already submitted by this seller ---
        existing_listing = Listing.objects.filter(
            seller=seller, external_id=data["external_id"]
        ).first()
        if existing_listing:
            # Return the existing job_id (idempotency).
            from jobs.models import AnalysisJob
            active_job = AnalysisJob.objects.filter(
                listing=existing_listing,
                status__in=[AnalysisJob.STATUS_QUEUED, AnalysisJob.STATUS_PROCESSING],
            ).first()
            if active_job:
                return Response(
                    {
                        "error": "CONFLICT",
                        "message": "This external_id already exists for this seller.",
                        "existing_listing_id": str(existing_listing.id),
                        "existing_job_id": str(active_job.id),
                    },
                    status=status.HTTP_409_CONFLICT,
                )

        # --- Create Listing ---
        listing = Listing.objects.create(
            seller=seller,
            external_id=data["external_id"],
            title=data["title"],
            description=data.get("description", ""),
            price=data["price"],
            currency=data["currency"],
            category=data["category"],
            attributes=data.get("attributes", {}),
        )

        # --- Upload images and create ListingImage records ---
        for sort_order, img_file in enumerate(images):
            ct = getattr(img_file, "content_type", "image/jpeg")
            try:
                object_key = upload_image(
                    file_obj=img_file,
                    listing_id=str(listing.id),
                    sort_order=sort_order,
                    content_type=ct,
                )
            except Exception as exc:
                # Roll back the listing if image upload fails.
                listing.delete()
                logger.error("ListingSubmitView: image upload failed: %s", exc)
                return Response(
                    {"detail": "Image upload failed. Please try again."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            ListingImage.objects.create(
                listing=listing,
                object_key=object_key,
                sort_order=sort_order,
            )

        # --- Create AnalysisJob and enqueue ---
        from jobs.models import AnalysisJob, ModelVersion

        active_model = ModelVersion.objects.filter(is_active=True).first()
        job = AnalysisJob.objects.create(
            listing=listing,
            model_version=active_model,
        )

        # Enqueue the analysis task (run_analysis_task is in fraud_engine/tasks.py).
        from fraud_engine.tasks import run_analysis_task
        run_analysis_task.apply_async(args=[str(job.id)], queue="ai_processing")

        return Response(
            {
                "listing_id": str(listing.id),
                "external_id": listing.external_id,
                "job_id": str(job.id),
                "status": "QUEUED",
                "poll_url": f"/api/v1/jobs/{job.id}/",
                "submitted_at": timezone.now().isoformat(),
            },
            status=status.HTTP_202_ACCEPTED,
        )
