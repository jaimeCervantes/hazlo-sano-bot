from enum import Enum
from typing import Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime

class MessageDirection(str, Enum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"

class MessageType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    INTERACTIVE = "interactive"

class MessageBase(BaseModel):
    user_id: int
    type: MessageType
    content: str
    direction: MessageDirection
    metadata: Optional[Dict[str, Any]] = None
    whatsapp_id: Optional[str] = None

class Message(MessageBase):
    id: int
    timestamp: datetime
