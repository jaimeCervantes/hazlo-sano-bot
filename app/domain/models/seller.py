import uuid
from datetime import datetime

from pydantic import BaseModel


class SellerBase(BaseModel):
    name: str
    category: str
    phone: str
    url: str | None = None
    description: str | None = None


class Seller(SellerBase):
    id: uuid.UUID
    created_at: datetime
