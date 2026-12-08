"""JWT serializers.

TokenObtainPairSerializer: access token only in the response body.
The refresh token is set as a cookie by the view — never in JSON.
"""

from rest_framework_simplejwt.serializers import TokenObtainPairSerializer as _Base


class CookieTokenObtainPairSerializer(_Base):
    """Drop the 'refresh' key from the validated data returned to the view.

    The view places the refresh token in an HttpOnly cookie instead, so the
    JSON response body must only contain 'access'.
    """

    def validate(self, attrs):
        data = super().validate(attrs)
        # Remove refresh from the response body — it travels via cookie only.
        self._refresh_token = data.pop("refresh", None)
        return data
