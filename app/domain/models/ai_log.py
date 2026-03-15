import uuid
from typing import Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime

class AiTrainingLog(BaseModel):
    id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    user_query: str
    prompt_used: str
    model_name: str
    raw_response: Dict[str, Any]
    response_text: str
    corrected_response: Optional[str] = None
    is_reviewed: bool = False
    is_good: bool = False
    latency_ms: Optional[int] = None
    tokens_used: Optional[int] = None
    created_at: datetime
