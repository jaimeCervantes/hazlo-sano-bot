from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class ProductBase(BaseModel):
    id: str  # retailer_id or unique identifier
    name: str
    price: float
    is_available: bool = True
    description: Optional[str] = None
    category: str = "general"  # e.g., food, service, community, health
    sub_category: Optional[str] = None  # e.g., fruit, gym, hiking_group
    image_url: Optional[str] = None  # URL for the product/service thumbnail
    product_url: Optional[str] = None  # URL for the product details (WhatsApp catalog, Amazon, etc.)
    tags: List[str] = Field(default_factory=list)  # e.g., ["organic", "cardio", "morning"]
    metadata: Dict[str, Any] = Field(default_factory=dict)  # Flexible field for additional info
    embedding: Optional[List[float]] = None  # Semantic representation (e.g., from Gemini)

class Product(ProductBase):
    pass
