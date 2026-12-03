from abc import ABC, abstractmethod
from typing import Any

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
    async def send_options_message(self, to: str, text: str, options: list[dict[str, str]]) -> bool:
        """Send a message with interactive options/buttons.

        Args:
            to: Recipient ID.
            text: Body text.
            options: List of dicts with 'title' and 'id' keys.
        """
        pass

    @abstractmethod
    async def start_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        """Starts showing a typing indicator to the user.

        Args:
            to: The recipient ID.
            message_id: Optional platform-specific message ID.
        """
        pass

    @abstractmethod
    async def stop_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        """Stops showing the typing indicator to the user.

        Args:
            to: The recipient ID.
            message_id: Optional platform-specific message ID.
        """
        pass

    async def answer_inline_query(self, inline_query_id: str, products: list[Any], settings: Any) -> bool:
        """Answers an inline query with a list of products. By default, unsupported."""
        return False


# Alias for backwards compatibility with any existing direct references
WhatsAppService = MessagingService


class IntentResolver(ABC):
    @abstractmethod
    async def resolve(self, text: str, context: dict[str, Any] | None = None) -> IntentResult:
        """Resolve user intent and return a structured result."""
        pass


class ImageFetcher(ABC):
    """Baja la imagen que un canal adjuntó a un mensaje.

    La referencia es lo que el canal entrega y lo único que se guarda o se registra: en Messenger, la
    URL pública del CDN; en Telegram, el `file_id`, porque su enlace de descarga lleva el token del bot.
    """

    @abstractmethod
    async def fetch(self, ref: str) -> tuple[bytes, str] | None:
        """Bytes y tipo de la imagen, o None si no se pudo bajar. La causa queda en el registro."""
        pass


class PromptProvider(ABC):
    @abstractmethod
    async def get_system_instruction(self) -> str:
        """Return the static system instructions for the model."""
        pass

    @abstractmethod
    async def build_prompt(self, text: str, context: dict[str, Any] | None = None) -> str:
        """Build the dynamic user-specific prompt content."""
        pass


class EmbeddingUnavailableError(Exception):
    """El servicio de embeddings no pudo contestar (cuota agotada, red, proveedor caído).

    Se lanza en vez de devolver un vector de ceros: un vector de ceros no se parece a nada, así que
    la búsqueda volvía vacía y el bot decía «no encontré productos» teniéndolos.
    """


class EmbeddingService(ABC):
    @abstractmethod
    async def generate_embedding(self, text: str) -> list[float]:
        """Generate a semantic embedding for the given text.

        Raises:
            EmbeddingUnavailableError: si el proveedor no puede generarlo.
        """
        pass
