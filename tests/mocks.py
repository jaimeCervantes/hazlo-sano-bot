from typing import Optional, List, Dict
from datetime import datetime
from zoneinfo import ZoneInfo

from app.domain import interfaces, entities


class InMemoryUserRepository(interfaces.UserRepository):
    def __init__(self):
        self.users: Dict[str, entities.User] = {}
        self.current_id = 1

    async def get_by_phone(self, phone_number: str) -> Optional[entities.User]:
        return self.users.get(phone_number)

    async def create(self, user: entities.UserBase) -> entities.User:
        new_user = entities.User(
            id=self.current_id,
            phone_number=user.phone_number,
            name=user.name,
            created_at=datetime.now(ZoneInfo("America/Mexico_City")),
        )
        self.users[user.phone_number] = new_user
        self.current_id += 1
        return new_user


class InMemoryMessageRepository(interfaces.MessageRepository):
    def __init__(self):
        self.messages: List[entities.Message] = []
        self.current_id = 1

    async def create(self, message: entities.MessageBase) -> entities.Message:
        new_message = entities.Message(
            id=self.current_id,
            user_id=message.user_id,
            type=message.type,
            content=message.content,
            direction=message.direction,
            metadata=message.metadata,
            whatsapp_id=message.whatsapp_id,
            timestamp=datetime.now(ZoneInfo("America/Mexico_City")),
        )
        self.messages.append(new_message)
        self.current_id += 1
        return new_message

    async def get_by_id(self, message_id: int) -> Optional[entities.Message]:
        for msg in self.messages:
            if msg.id == message_id:
                return msg
        return None

    async def get_by_whatsapp_id(self, whatsapp_id: str) -> Optional[entities.Message]:
        for msg in self.messages:
            if msg.whatsapp_id == whatsapp_id:
                return msg
        return None


class MockWhatsAppService(interfaces.WhatsAppService):
    def __init__(self):
        self.sent_messages: List[Dict] = []

    async def send_message(self, to: str, content: str) -> bool:
        print(f"Mock send_message called with to: {to}, content: {content}")
        self.sent_messages.append({"to": to, "content": content})
        return True


class MockIntentResolver(interfaces.IntentResolver):
    """Mock resolver that echoes back the input for testing."""

    async def resolve(self, text: str, context: Optional[Dict] = None) -> entities.IntentResult:
        return entities.IntentResult(
            intent="unknown",
            confidence=1.0,
            response_text=f"Mock response to: {text}"
        )
