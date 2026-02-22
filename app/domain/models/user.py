from typing import Optional
from pydantic import BaseModel
from datetime import datetime

class UserBase(BaseModel):
    external_id: str          # phone for WA/Telegram, user ID string for Instagram/Messenger
    name: Optional[str] = None

class User(UserBase):
    id: int
    created_at: datetime
