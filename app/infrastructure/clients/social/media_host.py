import logging
from pathlib import Path

import httpx

from app.domain.ports.social import MediaHostPort

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class MediaHostError(RuntimeError):
    pass


class StaticBaseUrlMediaHost(MediaHostPort):
    """Sirve la media desde una base pública ya existente, por nombre de archivo.

    Instagram, Threads, TikTok y WhatsApp no aceptan bytes: le pasan la URL a sus
    servidores para que descarguen el archivo. Si esa URL no responde, Meta no da un error
    útil — se limita a dejar el contenedor en ERROR sin decir por qué.

    Por eso aquí se comprueba con un HEAD que el archivo esté realmente publicado antes de
    mandar la URL. Convierte "el post falló en Instagram por motivos desconocidos" en
    "olvidaste subir sueno.jpg al hosting", que es un diagnóstico accionable.
    """

    def __init__(self, base_url: str, verify: bool = True):
        self.base_url = base_url.rstrip("/")
        self.verify = verify

    async def public_url(self, path: Path) -> str:
        if not self.base_url:
            raise MediaHostError(
                "falta SOCIAL_MEDIA_PUBLIC_BASE_URL: Instagram, Threads y WhatsApp descargan "
                "el archivo desde una URL pública y no pueden recibir bytes"
            )

        url = f"{self.base_url}/{path.name}"
        if self.verify:
            await self._ensure_reachable(url, path)
        return url

    @staticmethod
    async def _ensure_reachable(url: str, path: Path) -> None:
        try:
            async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT, follow_redirects=True) as client:
                response = await client.head(url)
        except httpx.HTTPError as exc:
            raise MediaHostError(f"no se pudo comprobar {url}: {exc}") from exc

        if response.is_error:
            raise MediaHostError(
                f"{url} responde {response.status_code}: '{path.name}' no está publicado en el hosting"
            )
