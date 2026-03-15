import uuid
from sqlalchemy import String, Float, Boolean, JSON, ForeignKey, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import Optional, List, Dict, Any
from pgvector.sqlalchemy import Vector
from .base import Base

class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    seller_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("sellers.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String)
    price: Mapped[float] = mapped_column(Float)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    product_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    category: Mapped[str] = mapped_column(String, default="general", index=True)
    sub_category: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    tags: Mapped[List[str]] = mapped_column(JSON, default=list) # Stored as JSON array
    metadata_info: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict) # Metadata field (renamed to avoid conflict)
    embedding: Mapped[Optional[List[float]]] = mapped_column(Vector(768), nullable=True) # Gemini text-embedding-004 uses 768 dims

    seller: Mapped[Optional["Seller"]] = relationship("Seller", back_populates="products")
