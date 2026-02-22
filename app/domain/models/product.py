from typing import Optional
from pydantic import BaseModel

class ProductBase(BaseModel):
    id: str # retailer_id
    name: str
    price: float
    is_available: bool = True
    description: Optional[str] = None

class Product(ProductBase):
    pass
