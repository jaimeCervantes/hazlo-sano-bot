import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from .base import Base


class SocialPost(Base):
    __tablename__ = "social_posts"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    """El id del frontmatter (`2026-08-01-sueno-profundo`), no un uuid: es lo que el autor
    escribe en el archivo y lo que hace idempotente volver a ejecutar el mismo comando."""

    body_hash: Mapped[str] = mapped_column(String(64))
    """Detecta que el archivo cambió después de publicarse, para poder avisar en vez de
    saltar en silencio una edición real."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SocialPostDelivery(Base):
    """Una fila por (publicación, red). Es lo que permite reintentar solo lo que falló."""

    __tablename__ = "social_post_deliveries"
    __table_args__ = (UniqueConstraint("post_id", "network", name="uq_social_post_deliveries_post_network"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    post_id: Mapped[str] = mapped_column(String(128), ForeignKey("social_posts.id", ondelete="CASCADE"), index=True)
    network: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))

    remote_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """Container de Meta, sesión de subida de YouTube, publish_id de TikTok. Se escribe en
    cuanto la subida arranca — no al confirmarse — porque es lo único que permite reanudar
    la consulta de un video ya transferido en vez de volver a subirlo."""

    remote_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
