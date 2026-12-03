import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class MessageChannel(StrEnum):
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"
    MESSENGER = "messenger"
    TELEGRAM = "telegram"
    UNKNOWN = "unknown"


class MessageDirection(StrEnum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"


class MessageType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    INTERACTIVE = "interactive"


class MessageBase(BaseModel):
    user_id: str
    type: MessageType
    content: str
    direction: MessageDirection
    channel: MessageChannel = MessageChannel.UNKNOWN
    metadata: dict[str, Any] | None = None
    external_message_id: str | None = None  # deduplication key (platform-agnostic)


class Message(MessageBase):
    id: uuid.UUID
    timestamp: datetime


# ── Channel-agnostic incoming message (parsed by each channel's infrastructure) ──


class IncomingMessage(BaseModel):
    """Platform-neutral representation of an inbound message.

    Created by each channel's payload parser (e.g. WhatsAppPayloadParser)
    and consumed by MessageUseCases.handle() with no channel-specific knowledge.
    """

    channel: MessageChannel
    sender_id: str  # phone for WA/Telegram, user ID string for Instagram/Messenger
    sender_name: str
    text: str
    external_message_id: str  # platform's own message ID — used for deduplication
    callback_data: str | None = None  # payload from button clicks (e.g. "more_recommendations")
    latitude: float | None = None  # populated when user shares a location
    longitude: float | None = None
    is_inline_query: bool = False
    inline_query_id: str | None = None
    # Imágenes adjuntas (p. ej. la captura de una publicación). Con imagen y sin texto, `text` es "".
    image_refs: list[str] = []
    # Fotos que el canal mandó juntas pero en avisos separados (un álbum de Telegram). Los mensajes con el
    # mismo `album_id` se atienden como uno solo.
    album_id: str | None = None
