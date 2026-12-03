"""Cómo baja cada canal las imágenes que le adjuntan a un mensaje."""

import logging
import mimetypes

import httpx

from app.domain.ports.services import ImageFetcher

logger = logging.getLogger(__name__)

# La captura de una publicación cabe de sobra en estos límites.
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TIMEOUT_S = 10.0


def _image_type(response: httpx.Response) -> str:
    return response.headers.get("content-type", "").split(";")[0].strip()


class HttpImageFetcher(ImageFetcher):
    """La referencia ya es un enlace público (el CDN de Messenger)."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self._transport = transport

    async def fetch(self, ref: str) -> tuple[bytes, str] | None:
        try:
            async with httpx.AsyncClient(
                timeout=IMAGE_TIMEOUT_S, follow_redirects=True, transport=self._transport
            ) as client:
                response = await client.get(ref)
                response.raise_for_status()
        except httpx.HTTPError as error:
            logger.warning("Could not download image for Gemini: %s", error)
            return None

        mime_type = _image_type(response)
        if not mime_type.startswith("image/") or len(response.content) > MAX_IMAGE_BYTES:
            logger.warning("Skipping attachment (type=%r, %d bytes)", mime_type, len(response.content))
            return None
        return response.content, mime_type


class TelegramImageFetcher(ImageFetcher):
    """La referencia es un `file_id`: se pide su ruta con `getFile` y se baja con el token.

    Ningún registro de aquí lleva una URL ni el texto de un `httpx.HTTPError`, porque los dos traen el
    token del bot. Solo el `file_id`, el tipo de error y el código HTTP.
    """

    def __init__(self, bot_token: str, transport: httpx.AsyncBaseTransport | None = None):
        self._api_url = f"https://api.telegram.org/bot{bot_token}"
        self._file_url = f"https://api.telegram.org/file/bot{bot_token}"
        self._transport = transport

    async def fetch(self, ref: str) -> tuple[bytes, str] | None:
        try:
            async with httpx.AsyncClient(timeout=IMAGE_TIMEOUT_S, transport=self._transport) as client:
                info = await client.get(f"{self._api_url}/getFile", params={"file_id": ref})
                body = info.json() if info.headers.get("content-type", "").startswith("application/json") else {}
                if info.status_code != 200 or not body.get("ok"):
                    logger.warning(
                        "Telegram getFile refused %s (HTTP %d): %s", ref, info.status_code, body.get("description")
                    )
                    return None

                result = body.get("result") or {}
                file_path = result.get("file_path")
                if not file_path:
                    logger.warning("Telegram getFile returned no file_path for %s", ref)
                    return None
                if (result.get("file_size") or 0) > MAX_IMAGE_BYTES:
                    logger.warning("Skipping Telegram photo %s (%d bytes)", ref, result["file_size"])
                    return None

                response = await client.get(f"{self._file_url}/{file_path}")
        except (httpx.HTTPError, ValueError) as error:
            # ValueError: `getFile` contestó JSON roto. Se sigue sin la imagen, igual que si fallara la red.
            logger.warning("Could not download Telegram photo %s: %s", ref, type(error).__name__)
            return None

        if response.status_code != 200:
            logger.warning("Could not download Telegram photo %s (HTTP %d)", ref, response.status_code)
            return None
        if len(response.content) > MAX_IMAGE_BYTES:
            logger.warning("Skipping Telegram photo %s (%d bytes)", ref, len(response.content))
            return None

        # Telegram sirve los archivos como `application/octet-stream`. Las fotos de `message.photo`
        # siempre son JPEG; la extensión de la ruta lo confirma cuando la hay.
        mime_type = _image_type(response)
        if not mime_type.startswith("image/"):
            mime_type = mimetypes.guess_type(file_path)[0] or "image/jpeg"
        if not mime_type.startswith("image/"):
            logger.warning("Skipping Telegram file %s (type=%r)", ref, mime_type)
            return None
        return response.content, mime_type
