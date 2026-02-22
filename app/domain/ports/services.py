from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from app.domain.models.intent import IntentResult

class MessagingService(ABC):
    @abstractmethod
    async def send_message(self, to: str, content: str) -> bool:
        pass

# Alias for backwards compatibility with any existing direct references
WhatsAppService = MessagingService

class IntentResolver(ABC):
    @abstractmethod
    async def resolve(self, text: str, context: Optional[Dict[str, Any]] = None) -> IntentResult:
        """Resolve user intent and return a structured result."""
        pass

class PromptProvider(ABC):
    @abstractmethod
    def build_prompt(self, text: str, context: Optional[Dict[str, Any]] = None) -> str:
        """Build a prompt string for the AI model."""
        pass
