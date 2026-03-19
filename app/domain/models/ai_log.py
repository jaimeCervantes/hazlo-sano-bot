import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AiTrainingLog(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None = None
    user_query: str
    prompt_used: str
    model_name: str
    raw_response: dict[str, Any]
    response_text: str
    corrected_response: str | None = None
    is_reviewed: bool = False
    is_good: bool = False
    latency_ms: int | None = None
    tokens_used: int | None = None
    created_at: datetime
