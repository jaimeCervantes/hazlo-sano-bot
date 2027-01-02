"""Cómo se nombra una falla de `httpx` sin copiar su texto."""

import httpx


def describe_http_error(error: httpx.HTTPError) -> str:
    """El tipo de error y, si hubo respuesta, su código HTTP.

    El texto de un `HTTPStatusError` incluye la URL completa, y las de Telegram llevan el token del bot.
    """
    if isinstance(error, httpx.HTTPStatusError):
        return f"{type(error).__name__} (HTTP {error.response.status_code})"
    return type(error).__name__
