"""Auth URL routes — mounted at /api/v1/auth/ by config/urls.py."""

from django.urls import path
from rest_framework_simplejwt.views import TokenVerifyView

from .views import CookieTokenRefreshView, LogoutView, TokenObtainView

urlpatterns = [
    path("token/", TokenObtainView.as_view(), name="token_obtain"),
    path("token/refresh/", CookieTokenRefreshView.as_view(), name="token_refresh"),
    path("token/verify/", TokenVerifyView.as_view(), name="token_verify"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
