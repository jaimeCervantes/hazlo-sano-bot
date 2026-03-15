from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from app.domain.models.intent import IntentResult

class MessagingService(ABC):
    @abstractmethod
    async def send_message(self, to: str, content: str) -> bool:
        pass

    @abstractmethod
    async def send_product_message(self, to: str, product: Any) -> bool:
        """Send a rich multimedia message containing product details (image, name, description, price)."""
        pass

    @abstractmethod
    async def start_typing_indicator(self, to: str, message_id: Optional[str] = None) -> None:
        """Starts showing a typing indicator to the user.
        
        Args:
            to: The recipient ID.
            message_id: Optional platform-specific message ID.
        """
        pass

    @abstractmethod
    async def stop_typing_indicator(self, to: str, message_id: Optional[str] = None) -> None:
        """Stops showing the typing indicator to the user.
        
        Args:
            to: The recipient ID.
            message_id: Optional platform-specific message ID.
        """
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
    def get_system_instruction(self) -> str:
        """Return the static system instructions for the model."""
        pass

    @abstractmethod
    def build_prompt(self, text: str, context: Optional[Dict[str, Any]] = None) -> str:
        """Build the dynamic user-specific prompt content."""
        pass

class EmbeddingService(ABC):
    @abstractmethod
    async def generate_embedding(self, text: str) -> List[float]:
        """Generate a semantic embedding for the given text."""
        pass
