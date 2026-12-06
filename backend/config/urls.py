"""Root URL configuration (docs/project-plan.md Day 3).

Only the admin and a health placeholder are wired on Day 3; the /api/v1/
routes land with the platform and listing endpoints (Days 5+).
"""
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    # Liveness stub; the real /api/v1/health/ arrives with the
    # platforms app (Day 5+). Registered under api/ so NGINX's health
    # location matches from day one.
    path("api/v1/health/", health),
]
