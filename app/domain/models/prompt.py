from datetime import datetime

from pydantic import BaseModel, Field


class Prompt(BaseModel):
    id: int | None = None
    name: str
    system_instruction: str
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
