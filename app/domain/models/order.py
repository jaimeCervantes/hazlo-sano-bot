import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class OrderStatus(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    PAID = "paid"
    PREPARING = "preparing"
    SHIPPED = "shipped"


class OrderBase(BaseModel):
    user_id: str
    items: list[dict[str, Any]] = []
    total: float = 0.0
    status: OrderStatus = OrderStatus.DRAFT


class Order(OrderBase):
    id: uuid.UUID
    created_at: datetime
