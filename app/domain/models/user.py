import uuid
from typing import Optional
from pydantic import BaseModel
from datetime import datetime

class UserBase(BaseModel):
    external_id: str          # phone for WA/Telegram, user ID string for Instagram/Messenger
    name: Optional[str] = None
    last_latitude: Optional[float] = None
    last_longitude: Optional[float] = None
    location_updated_at: Optional[datetime] = None

class User(UserBase):
    id: uuid.UUID
    created_at: datetime
