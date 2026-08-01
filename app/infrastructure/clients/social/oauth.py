"""Cambia un refresh token de larga duración por un access token de sesión.

YouTube y TikTok usan el mismo patrón OAuth2 con endpoints distintos. El token se cachea
en memoria mientras dure el proceso: un solo comando publica en varias redes y no tiene
sentido pedir credenciales nuevas para cada llamada.
"""

import logging
import time

import httpx

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=10.0)

EXPIRY_MARGIN_SECONDS = 60
"""Se renueva un minuto antes de tiempo: una subida larga no puede quedarse sin token a
la mitad."""


class OAuthError(RuntimeError):
    pass


class RefreshTokenAuth:
    def __init__(self, token_url: str, payload: dict[str, str], provider: str):
        self.token_url = token_url
        self.payload = payload
        self.provider = provider
        self._access_token: str | None = None
        self._expires_at: float = 0.0

    async def access_token(self) -> str:
        if self._access_token and time.monotonic() < self._expires_at - EXPIRY_MARGIN_SECONDS:
            return self._access_token

        try:
            async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
                response = await client.post(self.token_url, data=self.payload)
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OAuthError(f"{self.provider}: no se pudo renovar el token: {exc}") from exc

        if response.is_error or "access_token" not in body:
            detail = body.get("error_description") or body.get("error") or response.text[:200]
            raise OAuthError(
                f"{self.provider}: el refresh token no sirve ({detail}). "
                "Vuelve a ejecutar el script de autorización para obtener uno nuevo."
            )

        self._access_token = body["access_token"]
        self._expires_at = time.monotonic() + float(body.get("expires_in", 3600))
        return self._access_token


def google_auth(client_id: str, client_secret: str, refresh_token: str) -> RefreshTokenAuth:
    return RefreshTokenAuth(
        "https://oauth2.googleapis.com/token",
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        provider="YouTube",
    )


def tiktok_auth(client_key: str, client_secret: str, refresh_token: str) -> RefreshTokenAuth:
    return RefreshTokenAuth(
        "https://open.tiktokapis.com/v2/oauth/token/",
        {
            "client_key": client_key,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        provider="TikTok",
    )
