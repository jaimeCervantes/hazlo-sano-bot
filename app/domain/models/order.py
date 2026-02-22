from enum import Enum
from typing import List, Dict, Any
from pydantic import BaseModel
from datetime import datetime

class OrderStatus(str, Enum):
    DRAFT = "draft"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    PAID = "paid"
    PREPARING = "preparing"

class OrderBase(BaseModel):
    user_id: int
    items: List[Dict[str, Any]] = []
    total: float = 0.0
    status: OrderStatus = OrderStatus.DRAFT

class Order(OrderBase):
    id: int
    created_at: datetime
