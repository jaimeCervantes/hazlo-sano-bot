import uuid
from typing import Optional
from pydantic import BaseModel
from datetime import datetime

class SellerBase(BaseModel):
    name: str
    category: str
    phone: str
    url: Optional[str] = None
    description: Optional[str] = None

class Seller(SellerBase):
    id: uuid.UUID
    created_at: datetime
