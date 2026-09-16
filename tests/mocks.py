import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from app.domain.models import intent as intent_models
from app.domain.models import message as message_models
from app.domain.models import social_post as social_models
from app.domain.models import user as user_models
from app.domain.ports import repositories as ports
from app.domain.ports import services as service_ports


class InMemoryUserRepository(ports.UserRepository):
    def __init__(self):
        self.users: dict[str, user_models.User] = {}
        self.current_id = 1

    async def get_by_external_id(self, external_id: str) -> user_models.User | None:
        return self.users.get(external_id)

    async def create(self, user: user_models.UserBase) -> user_models.User:
        new_user = user_models.User(
            id=str(uuid.uuid4()),
            external_id=user.external_id,
            name=user.name,
            created_at=datetime.now(UTC),
        )
        self.users[user.external_id] = new_user
        self.current_id += 1
        return new_user

    async def update_location(self, user_id: str, latitude: float, longitude: float) -> user_models.User:
        for u in self.users.values():
            if u.id == user_id:
                u.last_latitude = latitude
                u.last_longitude = longitude
                u.location_updated_at = datetime.now(UTC)
                return u
        raise ValueError(f"User with id {user_id} not found")


class InMemoryMessageRepository(ports.MessageRepository):
    def __init__(self):
        self.messages: list[message_models.Message] = []
        self.current_id = 1

    async def create(self, message: message_models.MessageBase) -> message_models.Message:
        new_message = message_models.Message(
            id=uuid.uuid4(),
            user_id=message.user_id,
            type=message.type,
            content=message.content,
            direction=message.direction,
            channel=message.channel,
            metadata=message.metadata,
            external_message_id=message.external_message_id,
            timestamp=datetime.now(UTC),
        )
        self.messages.append(new_message)
        return new_message

    async def get_by_id(self, message_id: int) -> message_models.Message | None:
        for msg in self.messages:
            if msg.id == message_id:
                return msg
        return None

    async def get_by_external_message_id(self, external_message_id: str) -> message_models.Message | None:
        for msg in self.messages:
            if msg.external_message_id == external_message_id:
                return msg
        return None

    async def get_last_messages(self, user_id: str, limit: int = 5) -> list[message_models.Message]:
        msgs = [m for m in self.messages if m.user_id == user_id]
        return sorted(msgs, key=lambda x: x.timestamp, reverse=True)[:limit]


class InMemoryRecommendationRepository(ports.RecommendationRepository):
    """Las sesiones de recomendación en memoria, con la aceptación incluida.

    Guarda objetos sueltos y no filas porque es lo único que el orquestador lee de ellas: `id`,
    `intent`, `query`, `product_ids`, `created_at` y `accepted_at`.
    """

    def __init__(self):
        self.sessions: list[SimpleNamespace] = []

    async def create(
        self,
        user_id: str,
        intent: str,
        query: str | None = None,
        message_id: uuid.UUID | None = None,
        product_ids: list[uuid.UUID] | None = None,
        accepted: bool = True,
    ) -> SimpleNamespace:
        now = datetime.now(UTC)
        session = SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_id,
            intent=intent,
            query=query,
            message_id=message_id,
            product_ids=[str(pid) for pid in (product_ids or [])],
            created_at=now,
            accepted_at=now if accepted else None,
        )
        self.sessions.append(session)
        return session

    async def get_last_by_user(self, user_id: str) -> SimpleNamespace | None:
        owned = [s for s in self.sessions if s.user_id == user_id]
        return max(owned, key=lambda s: s.created_at) if owned else None

    async def add_product_ids(self, recommendation_id: uuid.UUID, product_ids: list[uuid.UUID]) -> None:
        for session in self.sessions:
            if session.id == recommendation_id:
                known = set(session.product_ids)
                known.update(str(pid) for pid in product_ids)
                session.product_ids = list(known)
                return

    async def mark_accepted(self, recommendation_id: uuid.UUID) -> None:
        for session in self.sessions:
            if session.id == recommendation_id and session.accepted_at is None:
                session.accepted_at = datetime.now(UTC)
                return


class MockWhatsAppService(service_ports.MessagingService):
    def __init__(self):
        self.sent_messages: list[dict] = []
        self.sent_products: list[dict] = []
        self.sent_options: list[dict] = []

    async def send_message(self, to: str, content: str) -> bool:
        print(f"Mock send_message called with to: {to}, content: {content}")
        self.sent_messages.append({"to": to, "content": content})
        return True

    async def send_product_message(self, to: str, product) -> bool:
        print(f"Mock send_product_message called with to: {to}, product: {product.name}")
        self.sent_products.append({"to": to, "product": product})
        return True

    async def send_options_message(self, to: str, text: str, options: list[dict[str, str]]) -> bool:
        print(f"Mock send_options_message called with to: {to}, text: {text}, options: {options}")
        self.sent_options.append({"to": to, "text": text, "options": options})
        return True

    async def start_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        print(f"Mock start_typing_indicator called with to: {to}, message_id: {message_id}")

    async def stop_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        print(f"Mock stop_typing_indicator called with to: {to}, message_id: {message_id}")


class MockIntentResolver(service_ports.IntentResolver):
    """Mock resolver that echoes back the input for testing."""

    async def resolve(self, text: str, context=None) -> intent_models.IntentResult:
        return intent_models.IntentResult(intent="unknown", confidence=1.0, response_text=f"Mock response to: {text}")


class MockEmbeddingService(service_ports.EmbeddingService):
    def __init__(self):
        # Se guarda lo que se pidió embeber porque es la única forma de comprobar, desde fuera, con
        # qué consulta se buscó: al aceptar una oferta la consulta es la original, no el «sí».
        self.embedded_texts: list[str] = []

    async def generate_embedding(self, text: str) -> list[float]:
        self.embedded_texts.append(text)
        return [0.0] * 768


class InMemorySocialPostRepository(ports.SocialPostRepository):
    def __init__(self):
        self.posts: dict[str, str] = {}
        self.deliveries: dict[str, dict[social_models.Network, social_models.PublishResult]] = {}

    async def ensure_post(self, post_id: str, body_hash: str) -> None:
        self.posts[post_id] = body_hash

    async def get_deliveries(self, post_id: str) -> dict[social_models.Network, social_models.PublishResult]:
        return dict(self.deliveries.get(post_id, {}))

    async def record_delivery(self, post_id: str, result: social_models.PublishResult) -> None:
        stored = self.deliveries.setdefault(post_id, {})
        # Refleja el COALESCE del repositorio real: al reanudar, el adaptador devuelve el
        # resultado final sin repetir la referencia, y perderla dejaría el video huérfano.
        if result.remote_ref is None and (previous := stored.get(result.network)):
            result = result.model_copy(update={"remote_ref": previous.remote_ref})
        stored[result.network] = result
