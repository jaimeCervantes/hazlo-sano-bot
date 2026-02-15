from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import String, DateTime, ForeignKey, Float, JSON, Enum as SAEnum
from app.domain.entities import MessageDirection, MessageType, OrderStatus
from sqlalchemy.sql import func
from typing import List, Optional
from datetime import datetime
from sqlalchemy.orm import DeclarativeBase

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    phone_number: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    messages: Mapped[List["Message"]] = relationship(back_populates="user")
    orders: Mapped[List["Order"]] = relationship(back_populates="user")

class Message(Base):
    __tablename__ = "messages"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[MessageType] = mapped_column(SAEnum(MessageType))
    content: Mapped[str] = mapped_column(String)
    direction: Mapped[MessageDirection] = mapped_column(SAEnum(MessageDirection))
    metadata_info: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    whatsapp_id: Mapped[Optional[str]] = mapped_column(String, unique=True, index=True, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    user: Mapped["User"] = relationship(back_populates="messages")

class Order(Base):
    __tablename__ = "orders"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    items: Mapped[dict] = mapped_column(JSON) # Storing list of items as JSON
    total: Mapped[float] = mapped_column(Float)
    status: Mapped[OrderStatus] = mapped_column(SAEnum(OrderStatus), default=OrderStatus.PENDING)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    user: Mapped["User"] = relationship(back_populates="orders")

class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String, primary_key=True, index=True) # Retailer ID
    name: Mapped[str] = mapped_column(String)
    price: Mapped[float] = mapped_column(Float)
    is_available: Mapped[bool] = mapped_column(default=True)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
