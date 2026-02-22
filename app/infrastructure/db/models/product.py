from sqlalchemy import String, Float
from sqlalchemy.orm import Mapped, mapped_column
from typing import Optional
from .base import Base

class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String, primary_key=True, index=True) # Retailer ID
    name: Mapped[str] = mapped_column(String)
    price: Mapped[float] = mapped_column(Float)
    is_available: Mapped[bool] = mapped_column(default=True)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
