"""Cliente HTTP compartido por los adaptadores de Meta (Página, Instagram, Threads).

Concentra la versión de la API y, sobre todo, el manejo de errores: Graph responde 400
con el motivo real dentro del cuerpo (`error.message`), así que un `raise_for_status`
pelado pierde justo la información que hace falta para diagnosticar. Aquí se extrae y se
propaga como excepción, para que el adaptador la convierta en un resultado FAILED con
causa legible en vez de un "400 Bad Request" mudo.
"""

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(60.0, connect=10.0)


class MetaGraphError(RuntimeError):
    """Error devuelto por Graph, con el mensaje que Meta explica de verdad."""

    def __init__(self, message: str, *, code: int | None = None, subcode: int | None = None):
        super().__init__(message)
        self.code = code
        self.subcode = subcode


class MetaGraphClient:
    def __init__(self, access_token: str, version: str = "v24.0", base_url: str = "https://graph.facebook.com"):
        self.access_token = access_token
        self.base_url = f"{base_url.rstrip('/')}/{version}"

    async def post(
        self,
        path: str,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {**(data or {}), "access_token": self.access_token}
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(f"{self.base_url}/{path.lstrip('/')}", data=payload, files=files)
        return self._unwrap(response, "POST", path)

    async def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        query = {**(params or {}), "access_token": self.access_token}
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.get(f"{self.base_url}/{path.lstrip('/')}", params=query)
        return self._unwrap(response, "GET", path)

    @staticmethod
    def _unwrap(response: httpx.Response, method: str, path: str) -> dict[str, Any]:
        try:
            body = response.json()
        except ValueError:
            raise MetaGraphError(
                f"{method} {path}: respuesta no-JSON [{response.status_code}]: {response.text[:200]}"
            ) from None

        if error := body.get("error"):
            logger.error("Graph %s %s falló: %s", method, path, error)
            raise MetaGraphError(
                error.get("message", "error desconocido de Graph"),
                code=error.get("code"),
                subcode=error.get("error_subcode"),
            )

        if response.is_error:
            raise MetaGraphError(f"{method} {path}: HTTP {response.status_code}: {response.text[:200]}")

        return body
