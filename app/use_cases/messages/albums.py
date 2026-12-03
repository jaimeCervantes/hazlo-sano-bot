"""Junta en un solo mensaje las fotos de un álbum que el canal manda en avisos separados.

La primera foto que llega espera unos segundos a las demás; las que llegan durante la espera se suman a
la suya y no se atienden por separado. La espera vive en la memoria del proceso: si el canal reparte un
álbum entre dos instancias, cada una contesta su parte (deuda con nombre en
`docs/features/telegram-imagenes.md`).
"""

import asyncio
import logging
import time

from app.domain.models.message import IncomingMessage

logger = logging.getLogger(__name__)

# Telegram manda las fotos de un álbum en milisegundos; 2 s cubren de sobra una red lenta.
ALBUM_WAIT_S = 2.0
# Cuánto se recuerda un álbum ya atendido, para no contestar otra vez por una foto rezagada.
_ANSWERED_TTL_S = 60.0

_AlbumKey = tuple[str, str, str]


def _order(msg: IncomingMessage) -> tuple[int, int | str]:
    """Los ids de Telegram son números consecutivos; se comparan como números, no como texto."""
    message_id = msg.external_message_id
    return (0, int(message_id)) if message_id.isdigit() else (1, message_id)


def _merge(photos: list[IncomingMessage]) -> IncomingMessage:
    photos = sorted(photos, key=_order)
    first = photos[0]
    return first.model_copy(
        update={
            "text": "\n".join(p.text for p in photos if p.text),
            "image_refs": [ref for p in photos for ref in p.image_refs],
        }
    )


class AlbumCollector:
    def __init__(self, wait_s: float = ALBUM_WAIT_S):
        self.wait_s = wait_s
        self._pending: dict[_AlbumKey, list[IncomingMessage]] = {}
        self._answered: dict[_AlbumKey, float] = {}

    async def collect(self, msg: IncomingMessage) -> IncomingMessage | None:
        """El álbum completo para quien llegó primero; None para las demás fotos del mismo álbum."""
        if not msg.album_id:
            return msg

        # `media_group_id` no promete ser único entre chats: la clave lleva también a quien escribe.
        key = (msg.channel.value, msg.sender_id, msg.album_id)
        self._forget_old_albums()
        if key in self._answered:
            logger.info("Dropping photo %s: album %s was already answered", msg.external_message_id, msg.album_id)
            return None
        if key in self._pending:
            self._pending[key].append(msg)
            return None

        self._pending[key] = [msg]
        try:
            await asyncio.sleep(self.wait_s)
        finally:
            photos = self._pending.pop(key)
            self._answered[key] = time.monotonic()
        logger.info("Album %s: %d photo(s) answered as one message", msg.album_id, len(photos))
        return _merge(photos)

    def _forget_old_albums(self) -> None:
        cutoff = time.monotonic() - _ANSWERED_TTL_S
        for key in [k for k, answered_at in self._answered.items() if answered_at < cutoff]:
            del self._answered[key]
