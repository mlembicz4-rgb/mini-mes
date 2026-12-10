from datetime import datetime, timedelta, timezone
import jwt
from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework import authentication, exceptions

from .models import Uzytkownik


def generate_jwt(user: Uzytkownik) -> str:
    payload = {
        "user_id": user.id_uzytkownika,
        "login": user.login,
        "rola": user.rola,
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


class JWTAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        auth_header = authentication.get_authorization_header(request).decode("utf-8")
        if not auth_header or not auth_header.startswith(f"{self.keyword} "):
            return None

        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            raise exceptions.AuthenticationFailed("Token wygasł. Zaloguj się ponownie.")
        except jwt.InvalidTokenError:
            raise exceptions.AuthenticationFailed("Nieprawidłowy token uwierzytelniający.")

        try:
            user = Uzytkownik.objects.get(
                id_uzytkownika=payload["user_id"], is_active=True
            )
        except Uzytkownik.DoesNotExist:
            raise exceptions.AuthenticationFailed("Użytkownik nie istnieje lub jest nieaktywny.")

        return (user, token)


class JWTAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "mes.auth.JWTAuthentication"
    name = "BearerAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
