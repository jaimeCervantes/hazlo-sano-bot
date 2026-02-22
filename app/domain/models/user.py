from typing import Optional
from pydantic import BaseModel
from datetime import datetime

class UserBase(BaseModel):
    phone_number: str
    name: Optional[str] = None
    
class User(UserBase):
    id: int
    created_at: datetime
