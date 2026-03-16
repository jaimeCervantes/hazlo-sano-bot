import uuid
from typing import Optional, List, Dict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from app.domain.ports import repositories as ports
from app.domain.ports import services as service_ports
from app.domain.models import user as user_models
from app.domain.models import message as message_models
from app.domain.models import intent as intent_models
from app.domain.models import order as order_models


class InMemoryUserRepository(ports.UserRepository):
    def __init__(self):
        self.users: Dict[str, user_models.User] = {}
        self.current_id = 1

    async def get_by_external_id(self, external_id: str) -> Optional[user_models.User]:
        return self.users.get(external_id)

    async def create(self, user: user_models.UserBase) -> user_models.User:
        new_user = user_models.User(
            id=self.current_id,
            external_id=user.external_id,
            name=user.name,
            created_at=datetime.now(ZoneInfo("America/Mexico_City")),
        )
        self.users[user.external_id] = new_user
        self.current_id += 1
        return new_user

    async def update_location(self, user_id: uuid.UUID, latitude: float, longitude: float) -> user_models.User:
        for u in self.users.values():
            if u.id == user_id:
                u.last_latitude = latitude
                u.last_longitude = longitude
                u.location_updated_at = datetime.now(timezone.utc)
                return u
        raise ValueError(f"User with id {user_id} not found")


class InMemoryMessageRepository(ports.MessageRepository):
    def __init__(self):
        self.messages: List[message_models.Message] = []
        self.current_id = 1

    async def create(self, message: message_models.MessageBase) -> message_models.Message:
        new_message = message_models.Message(
            id=self.current_id,
            user_id=message.user_id,
            type=message.type,
            content=message.content,
            direction=message.direction,
            channel=message.channel,
            metadata=message.metadata,
            external_message_id=message.external_message_id,
            timestamp=datetime.now(ZoneInfo("America/Mexico_City")),
        )
        self.messages.append(new_message)
        self.current_id += 1
        return new_message

    async def get_by_id(self, message_id: int) -> Optional[message_models.Message]:
        for msg in self.messages:
            if msg.id == message_id:
                return msg
        return None

    async def get_by_external_message_id(self, external_message_id: str) -> Optional[message_models.Message]:
        for msg in self.messages:
            if msg.external_message_id == external_message_id:
                return msg
        return None

    async def get_last_messages(self, user_id: int, limit: int = 5) -> List[message_models.Message]:
        msgs = [m for m in self.messages if m.user_id == user_id]
        return sorted(msgs, key=lambda x: x.timestamp, reverse=True)[:limit]


class MockWhatsAppService(service_ports.MessagingService):
    def __init__(self):
        self.sent_messages: List[Dict] = []
        self.sent_products: List[Dict] = []

    async def send_message(self, to: str, content: str) -> bool:
        print(f"Mock send_message called with to: {to}, content: {content}")
        self.sent_messages.append({"to": to, "content": content})
        return True

    async def send_product_message(self, to: str, product) -> bool:
        print(f"Mock send_product_message called with to: {to}, product: {product.name}")
        self.sent_products.append({"to": to, "product": product})
        return True

    async def start_typing_indicator(self, to: str, message_id: Optional[str] = None) -> None:
        print(f"Mock start_typing_indicator called with to: {to}, message_id: {message_id}")

    async def stop_typing_indicator(self, to: str, message_id: Optional[str] = None) -> None:
        print(f"Mock stop_typing_indicator called with to: {to}, message_id: {message_id}")


class MockIntentResolver(service_ports.IntentResolver):
    """Mock resolver that echoes back the input for testing."""

    async def resolve(self, text: str, context=None) -> intent_models.IntentResult:
        return intent_models.IntentResult(
            intent="unknown",
            confidence=1.0,
            response_text=f"Mock response to: {text}"
        )


class MockEmbeddingService(service_ports.EmbeddingService):
    async def generate_embedding(self, text: str) -> List[float]:
        return [0.0] * 768
