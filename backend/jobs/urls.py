"""Jobs URL routes — mounted at /api/v1/ by config/urls.py."""

from django.urls import path

from .views import JobStatusView

urlpatterns = [
    path("jobs/<uuid:job_id>/", JobStatusView.as_view(), name="job_status"),
]
