import uuid
from datetime import datetime

from pydantic import BaseModel


class SellerBase(BaseModel):
    name: str
    category: str
    phone: str
    url: str | None = None
    logo_url: str | None = None
    description: str | None = None
    has_membership: bool = False
    has_paid_ads: bool = False


class Seller(SellerBase):
    id: uuid.UUID
    created_at: datetime
