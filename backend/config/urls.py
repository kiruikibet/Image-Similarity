"""Root URL configuration.

Day 3  — admin + health stub
Day 4  — /api/v1/auth/
Day 5  — /api/v1/platforms/
Day 9  — /api/v1/listings/ + /api/v1/jobs/
Day 28+ — /api/v1/moderation/, /api/v1/assessments/, /api/v1/intelligence/
"""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", health),
    # Auth (Day 4)
    path("api/v1/auth/", include("accounts.urls")),
    # Platforms (Day 5)
    path("api/v1/", include("platforms.urls")),
    # Marketplace — listing submission (Day 9)
    path("api/v1/", include("marketplace.urls")),
    # Jobs — status polling (Day 9)
    path("api/v1/", include("jobs.urls")),
]
