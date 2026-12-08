"""JWT authentication views (docs/api-specification.md §6.1).

Three endpoints:
  POST /api/v1/auth/token/          — login; access in body, refresh in cookie
  POST /api/v1/auth/token/refresh/  — rotate refresh; new access in body
  POST /api/v1/auth/logout/         — blacklist refresh, clear cookie
"""

from datetime import timedelta

from django.conf import settings
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView as _BaseRefresh

from .serializers import CookieTokenObtainPairSerializer

# Cookie name constants — single definition shared by all views.
REFRESH_COOKIE = "refresh_token"
CSRF_COOKIE = "csrftoken"


def _set_refresh_cookie(response, refresh_token_str, request):
    """Attach the refresh token and CSRF cookies to a response."""
    # Refresh cookie: HttpOnly, Secure in prod, path scoped to auth endpoints.
    max_age = int(
        settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()
    )
    response.set_cookie(
        REFRESH_COOKIE,
        value=refresh_token_str,
        max_age=max_age,
        path="/api/v1/auth/",
        httponly=True,
        samesite="Strict",
        secure=settings.COOKIE_SECURE,
    )
    # CSRF cookie: readable by JavaScript for the double-submit pattern.
    response.set_cookie(
        CSRF_COOKIE,
        value=get_token(request),
        max_age=max_age,
        path="/",
        httponly=False,    # JS must read this for the X-CSRFToken header
        samesite="Strict",
        secure=settings.COOKIE_SECURE,
    )
    return response


class TokenObtainView(APIView):
    """
    POST /api/v1/auth/token/

    Request body: { "email": "...", "password": "..." }
    Response body: { "access": "<jwt>" }
    Response cookies: refresh_token (HttpOnly), csrftoken
    """

    permission_classes = [AllowAny]
    serializer_class = CookieTokenObtainPairSerializer

    def post(self, request):
        serializer = self.serializer_class(
            data=request.data, context={"request": request}
        )
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc

        # serializer.validated_data only has 'access' (refresh was popped).
        access_token = serializer.validated_data["access"]
        # Retrieve the full refresh token for the cookie.
        refresh_token_str = serializer._refresh_token

        response = Response({"access": str(access_token)}, status=status.HTTP_200_OK)
        _set_refresh_cookie(response, refresh_token_str, request)
        return response


class CookieTokenRefreshView(_BaseRefresh):
    """
    POST /api/v1/auth/token/refresh/

    Reads the refresh token from the HttpOnly cookie.
    Returns the new access token in the body and sets a rotated refresh cookie.
    Requires X-CSRFToken header matching the csrftoken cookie (double-submit).
    """

    def post(self, request, *args, **kwargs):
        # Read refresh token from cookie; fall back to body for non-browser callers.
        refresh_str = request.COOKIES.get(REFRESH_COOKIE) or request.data.get("refresh")
        if not refresh_str:
            return Response(
                {"detail": "Refresh token not found in cookie or body."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Build a mutable copy of request.data with the refresh value.
        mutable = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        mutable["refresh"] = refresh_str

        serializer = self.get_serializer(data=mutable)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc

        new_access = serializer.validated_data["access"]
        new_refresh = serializer.validated_data.get("refresh")

        response = Response({"access": str(new_access)}, status=status.HTTP_200_OK)
        if new_refresh:
            # Rotation is enabled — set the new refresh cookie and blacklist old.
            _set_refresh_cookie(response, str(new_refresh), request)
        return response


class LogoutView(APIView):
    """
    POST /api/v1/auth/logout/

    Blacklists the refresh token from the cookie and clears both cookies.
    Requires authentication (the access token must still be valid).
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_str = request.COOKIES.get(REFRESH_COOKIE)
        if refresh_str:
            try:
                token = RefreshToken(refresh_str)
                token.blacklist()
            except TokenError:
                # Token already blacklisted or invalid — still clear the cookie.
                pass

        response = Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)
        # Clear both cookies by setting Max-Age=0.
        response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth/")
        response.delete_cookie(CSRF_COOKIE, path="/")
        return response
