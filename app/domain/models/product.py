import uuid
from typing import Any

from pydantic import BaseModel, Field

from .seller import Seller


class ProductBase(BaseModel):
    name: str
    price: float
    is_available: bool = True
    description: str | None = None
    category: str = "general"  # e.g., food, service, community, health
    sub_category: str | None = None  # e.g., fruit, gym, hiking_group
    image_url: str | None = None  # URL for the product/service thumbnail
    product_url: str | None = None  # URL for the product details (WhatsApp catalog, Amazon, etc.)
    tags: list[str] = Field(default_factory=list)  # e.g., ["organic", "cardio", "morning"]
    metadata: dict[str, Any] = Field(default_factory=dict)  # Flexible field for additional info
    embedding: list[float] | None = None  # Semantic representation (e.g., from Gemini)
    seller_id: uuid.UUID | None = None
    seller: Seller | None = None


class Product(ProductBase):
    id: uuid.UUID
