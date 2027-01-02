import logging

import httpx

from app.domain.models.social_post import (
    MediaAsset,
    MediaVariant,
    Network,
    PublishResult,
    PublishStatus,
    SocialPost,
)
from app.domain.ports.social import SocialPublisherPort
from app.infrastructure.clients.http_errors import describe_http_error

logger = logging.getLogger(__name__)

TELEGRAM_UPLOAD_LIMIT = 50 * 1024 * 1024
"""Tope de la Bot API. Es el más bajo de todas las redes junto con WhatsApp, así que un
video que YouTube acepta sin parpadear rebota justo aquí."""

DEFAULT_TIMEOUT = httpx.Timeout(120.0, connect=10.0)


class TelegramPublisher(SocialPublisherPort):
    """Publica en un canal o grupo de Telegram.

    Es la red más simple de todas y la única síncrona de punta a punta, así que sirve de
    banco de pruebas del pipeline completo antes de pelear con Graph API.

    Envía texto plano a propósito: el copy de un post lleva emoji y puntuación que
    MarkdownV2 obligaría a escapar carácter a carácter, y un escape mal puesto rompe el
    mensaje entero.
    """

    network = Network.TELEGRAM
    accepted_media = (MediaVariant.IMAGE, MediaVariant.HORIZONTAL, MediaVariant.VERTICAL)
    requires_media = False
    max_media_bytes = TELEGRAM_UPLOAD_LIMIT

    def __init__(self, bot_token: str, chat_id: str):
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        self.chat_id = chat_id

    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        caption = post.body_for(self.network)

        try:
            if media is None:
                body = await self._call("sendMessage", data={"chat_id": self.chat_id, "text": caption})
            else:
                method, field = ("sendVideo", "video") if media.is_video else ("sendPhoto", "photo")
                with media.path.open("rb") as handle:
                    body = await self._call(
                        method,
                        data={"chat_id": self.chat_id, "caption": caption[:1024]},
                        files={field: (media.path.name, handle)},
                    )
        except httpx.HTTPError as exc:
            return PublishResult(network=self.network, status=PublishStatus.FAILED, error=describe_http_error(exc))
        except (OSError, RuntimeError) as exc:
            return PublishResult(network=self.network, status=PublishStatus.FAILED, error=str(exc))

        result = body.get("result", {})
        message_id = result.get("message_id")
        return PublishResult(
            network=self.network,
            status=PublishStatus.PUBLISHED,
            remote_ref=str(message_id) if message_id else None,
            remote_url=self._permalink(result),
        )

    async def _call(self, method: str, data: dict, files: dict | None = None) -> dict:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(f"{self.base_url}/{method}", data=data, files=files)

        try:
            body = response.json()
        except ValueError:
            raise RuntimeError(f"{method}: respuesta no-JSON [{response.status_code}]: {response.text[:200]}") from None

        # Telegram responde 200 con `ok: false` y el motivo en `description`; sin esto el
        # fallo pasaría por éxito.
        if not body.get("ok"):
            raise RuntimeError(f"{method}: {body.get('description', 'error desconocido de Telegram')}")
        return body

    @staticmethod
    def _permalink(result: dict) -> str | None:
        username = result.get("chat", {}).get("username")
        message_id = result.get("message_id")
        return f"https://t.me/{username}/{message_id}" if username and message_id else None
