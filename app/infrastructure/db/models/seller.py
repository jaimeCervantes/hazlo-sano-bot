import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.domain.models import Product
from app.domain.models.branch import Branch

from .base import Base


class Seller(Base):
    __tablename__ = "sellers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String)
    # The `<handle>` in hazlosano.com/tienda/<handle>. Nullable: the bot creates sellers that
    # never get a public page; the website always writes one.
    slug: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    category: Mapped[str] = mapped_column(String)
    phone: Mapped[str] = mapped_column(String, unique=True, index=True)
    url: Mapped[str | None] = mapped_column(String, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String, nullable=True)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    has_membership: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), nullable=False)
    has_paid_ads: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    products: Mapped[list[Product]] = relationship("Product", back_populates="seller")
    branches: Mapped[list[Branch]] = relationship("Branch", back_populates="seller")
