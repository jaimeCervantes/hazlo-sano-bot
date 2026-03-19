import uuid

from pydantic import BaseModel


class BranchBase(BaseModel):
    seller_id: uuid.UUID
    name: str
    latitude: float
    longitude: float


class Branch(BranchBase):
    id: uuid.UUID
