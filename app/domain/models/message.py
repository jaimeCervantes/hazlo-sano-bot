import uuid
from enum import Enum
from typing import Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime


class MessageChannel(str, Enum):
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"
    MESSENGER = "messenger"
    TELEGRAM = "telegram"
    UNKNOWN = "unknown"


class MessageDirection(str, Enum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"


class MessageType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    INTERACTIVE = "interactive"


class MessageBase(BaseModel):
    user_id: uuid.UUID
    type: MessageType
    content: str
    direction: MessageDirection
    channel: MessageChannel = MessageChannel.UNKNOWN
    metadata: Optional[Dict[str, Any]] = None
    external_message_id: Optional[str] = None   # deduplication key (platform-agnostic)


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
    sender_id: str           # phone for WA/Telegram, user ID string for Instagram/Messenger
    sender_name: str
    text: str
    external_message_id: str  # platform's own message ID — used for deduplication
    latitude: Optional[float] = None   # populated when user shares a location
    longitude: Optional[float] = None
