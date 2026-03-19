import uuid
from datetime import datetime

from pydantic import BaseModel


class UserBase(BaseModel):
    external_id: str  # phone for WA/Telegram, user ID string for Instagram/Messenger
    name: str | None = None
    last_latitude: float | None = None
    last_longitude: float | None = None
    location_updated_at: datetime | None = None


class User(UserBase):
    id: uuid.UUID
    created_at: datetime
