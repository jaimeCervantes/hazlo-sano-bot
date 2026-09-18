from typing import Any

from pydantic import BaseModel


class IntentResult(BaseModel):
    intent: str
    confidence: float
    entities: dict[str, Any] = {}
    response_text: str | None = None
    seeks_product: bool = False
