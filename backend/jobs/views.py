"""Job status polling (docs/api-specification.md §6.5, docs/project-plan.md Day 9).

GET /api/v1/jobs/{job_id}/
  - Authenticated by Platform API key OR JWT (Moderator/Admin).
  - Platform key: returns only jobs belonging to this platform's listings.
  - JWT: returns any job.
"""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsModeratorOrAdmin
from platforms.authentication import PlatformPrincipal
from platforms.permissions import IsPlatform
from rest_framework.permissions import IsAuthenticated


class JobStatusView(APIView):
    """GET /api/v1/jobs/{job_id}/"""

    # Allow platform keys OR authenticated dashboard users.
    permission_classes = [IsAuthenticated]

    def get(self, request, job_id):
        from jobs.models import AnalysisJob

        try:
            job = AnalysisJob.objects.select_related(
                "listing__seller__platform", "model_version"
            ).get(id=job_id)
        except AnalysisJob.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        # Platform key: enforce platform isolation.
        if isinstance(request.user, PlatformPrincipal):
            if str(job.listing.seller.platform_id) != str(request.user.platform_id):
                return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        payload = {
            "id": str(job.id),
            "listing_id": str(job.listing_id),
            "status": job.status,
            "queued_at": job.queued_at,
            "started_at": job.started_at,
            "completed_at": job.completed_at,
            "assessment_id": None,
        }

        if job.status == AnalysisJob.STATUS_FAILED:
            payload["error"] = job.error_detail.get("exception", "Unknown error")

        # Once RiskAssessment exists (Day 28+), populate assessment_id here.

        return Response(payload)
