import uuid

from geoalchemy2 import Geography
from sqlalchemy import ForeignKey, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.models.seller import Seller

from .base import Base


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sellers.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    address: Mapped[str] = mapped_column(String)
    map_url: Mapped[str] = mapped_column(String)
    # Store coordinates using EPSG:4326 (common WGS84 coordinates)
    location = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)

    seller: Mapped[Seller] = relationship("Seller", back_populates="branches")
