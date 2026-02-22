from typing import Optional, Dict, Any
from pydantic import BaseModel

class IntentResult(BaseModel):
    intent: str
    confidence: float
    entities: Dict[str, Any] = {}
    response_text: Optional[str] = None
