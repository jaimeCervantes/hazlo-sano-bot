import uuid
from sqlalchemy import String, DateTime, ForeignKey, Enum as SAEnum, JSON, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional
from app.domain.models.message import MessageType, MessageDirection, MessageChannel
from .base import Base

class Message(Base):
    __tablename__ = "messages"
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    type: Mapped[MessageType] = mapped_column(SAEnum(MessageType))
    content: Mapped[str] = mapped_column(String)
    direction: Mapped[MessageDirection] = mapped_column(SAEnum(MessageDirection))
    channel: Mapped[MessageChannel] = mapped_column(SAEnum(MessageChannel), default=MessageChannel.UNKNOWN)
    metadata_info: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    external_message_id: Mapped[Optional[str]] = mapped_column(String, unique=True, index=True, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    user: Mapped["User"] = relationship("User", back_populates="messages")
