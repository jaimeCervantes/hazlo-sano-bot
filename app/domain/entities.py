from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field

class MessageDirection(str, Enum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"

class MessageType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    INTERACTIVE = "interactive"

class UserBase(BaseModel):
    phone_number: str
    name: Optional[str] = None
    
class User(UserBase):
    id: int
    created_at: datetime
    
class MessageBase(BaseModel):
    user_id: int
    type: MessageType
    content: str
    direction: MessageDirection
    metadata: Optional[Dict[str, Any]] = None
    whatsapp_id: Optional[str] = None

class Message(MessageBase):
    id: int
    timestamp: datetime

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

class ProductBase(BaseModel):
    id: str # retailer_id
    name: str
    price: float
    is_available: bool = True
    description: Optional[str] = None

class Product(ProductBase):
    pass

class IntentResult(BaseModel):
    intent: str
    confidence: float
    entities: Dict[str, Any] = {}
    response_text: Optional[str] = None
