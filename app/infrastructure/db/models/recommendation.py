import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.domain.models import Message, User

from .base import Base


class ProductRecommendation(Base):
    __tablename__ = "product_recommendations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False, index=True)
    message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("messages.id"), nullable=True)
    intent: Mapped[str] = mapped_column(String, nullable=False)
    query: Mapped[str | None] = mapped_column(String, nullable=True)
    product_ids: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default=text("'[]'::jsonb")
    )  # Stored as JSON array of product UUID strings
    # Nulo mientras la oferta de catálogo siga sin contestar. Con fecha, la persona pidió que
    # buscáramos —o nunca se le preguntó, que es el caso de todo lo anterior a la migración 0056.
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship("User", backref="recommendations")
    message: Mapped[Message] = relationship("Message", backref="recommendations")
