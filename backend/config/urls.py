"""Root URL configuration.

Grows with the project:
  Day 3  — admin + health stub
  Day 4  — /api/v1/auth/
  Day 5  — /api/v1/platforms/
  Day 9+ — /api/v1/listings/, /api/v1/jobs/, etc.
"""
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", health),
    # Authentication (Day 4)
    path("api/v1/auth/", include("accounts.urls")),
    # Platform management (Day 5)
    path("api/v1/", include("platforms.urls")),
]
