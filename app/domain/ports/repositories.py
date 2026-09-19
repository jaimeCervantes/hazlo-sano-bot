import uuid
from abc import ABC, abstractmethod
from typing import Any

from app.domain.models.ai_log import AiTrainingLog
from app.domain.models.message import Message, MessageBase
from app.domain.models.order import Order, OrderBase
from app.domain.models.practice import Practice
from app.domain.models.product import Product
from app.domain.models.prompt import Prompt
from app.domain.models.social_post import Network, PublishResult
from app.domain.models.user import User, UserBase


class UserRepository(ABC):
    @abstractmethod
    async def get_by_external_id(self, external_id: str) -> User | None:
        pass

    @abstractmethod
    async def create(self, user: UserBase) -> User:
        pass

    @abstractmethod
    async def update_location(self, user_id: str, latitude: float, longitude: float) -> User:
        """Persist the user's last known geographic coordinates."""
        pass


class MessageRepository(ABC):
    @abstractmethod
    async def create(self, message: MessageBase) -> Message:
        pass

    @abstractmethod
    async def get_by_id(self, message_id: uuid.UUID) -> Message | None:
        pass

    @abstractmethod
    async def get_by_external_message_id(self, external_message_id: str) -> Message | None:
        pass

    @abstractmethod
    async def get_last_messages(self, user_id: str, limit: int = 5) -> list[Message]:
        pass


class OrderRepository(ABC):
    @abstractmethod
    async def create(self, order: OrderBase) -> Order:
        pass

    @abstractmethod
    async def get_active_order(self, user_id: str) -> Order | None:
        pass

    @abstractmethod
    async def update(self, order: Order) -> Order:
        pass


class ProductRepository(ABC):
    @abstractmethod
    async def get_all(self) -> list[Product]:
        pass

    @abstractmethod
    async def get_by_id(self, product_id: uuid.UUID) -> Product | None:
        pass

    @abstractmethod
    async def get_by_category(self, category: str) -> list[Product]:
        pass

    @abstractmethod
    async def create(self, product: Product) -> Product:
        pass

    @abstractmethod
    async def update(self, product: Product) -> Product:
        pass

    @abstractmethod
    async def search_semantic(
        self,
        embedding: list[float],
        pool_size: int = 20,
        final_limit: int = 5,
        threshold: float | None = None,
        exclude_ids: list[uuid.UUID] | None = None,
    ) -> list[Product]:
        """Search products using vector similarity with diversity sampling."""
        pass

    @abstractmethod
    async def search_semantic_near(
        self,
        embedding: list[float],
        latitude: float,
        longitude: float,
        radius_m: int = 10000,
        pool_size: int = 20,
        final_limit: int = 5,
        threshold: float | None = None,
        exclude_ids: list[uuid.UUID] | None = None,
    ) -> list[Product]:
        """Search products using vector similarity with diversity sampling, filtered to nearby sellers."""
        pass

    @abstractmethod
    async def search_by_text(self, query: str, limit: int = 20) -> list[Product]:
        """Fast relational text search (e.g. using ILIKE) for inline queries."""
        pass


class PracticeRepository(ABC):
    """El catálogo de prácticas de los cuatro pilares, que administra comida-justa.

    Este backend es **lector**: siembra el sitio, consulta el bot. Escribirlo desde los dos lados
    sería una carrera sin árbitro sobre contenido curado.
    """

    @abstractmethod
    async def pillar_for_intent(self, intent: str) -> str | None:
        """El pilar que corresponde a una intención del resolutor, o None si no es de pilar."""
        pass

    @abstractmethod
    async def recommend(
        self,
        embedding: list[float],
        locale: str = "es",
        pillar_key: str | None = None,
        threshold: float | None = None,
        limit: int = 1,
        exclude_keys: list[str] | None = None,
    ) -> list[Practice]:
        """Las prácticas más cercanas a la consulta, con su ancla, su mínimo y su evidencia."""
        pass


class AiTrainingLogRepository(ABC):
    @abstractmethod
    async def create(self, log: AiTrainingLog) -> AiTrainingLog:
        pass

    @abstractmethod
    async def update(self, log: AiTrainingLog) -> AiTrainingLog:
        pass


class RecommendationRepository(ABC):
    @abstractmethod
    async def create(
        self,
        user_id: str,
        intent: str,
        query: str | None = None,
        message_id: uuid.UUID | None = None,
        product_ids: list[uuid.UUID] | None = None,
        accepted: bool = True,
    ) -> Any:
        """La sesión de recomendación.

        `accepted=False` la abre como una **oferta**: se preguntó si buscamos y todavía nadie ha
        contestado. Por omisión nace aceptada, porque buscar sin preguntar sigue siendo lo correcto
        cuando la persona pidió el producto ella misma.
        """
        pass

    @abstractmethod
    async def get_last_by_user(self, user_id: str) -> Any:
        pass

    @abstractmethod
    async def add_product_ids(self, recommendation_id: uuid.UUID, product_ids: list[uuid.UUID]) -> None:
        pass

    @abstractmethod
    async def mark_accepted(self, recommendation_id: uuid.UUID) -> None:
        """Deja constancia de que la persona sí quería el catálogo.

        Es lo que separa «se le ofreció» de «lo pidió», que es la pregunta de producto que hasta
        ahora no se podía contestar con datos.
        """
        pass


class PromptRepository(ABC):
    @abstractmethod
    async def get_by_name(self, name: str) -> Prompt | None:
        pass

    @abstractmethod
    async def create(self, prompt: Prompt) -> Prompt:
        pass


class SocialPostRepository(ABC):
    """Ledger de publicaciones: qué salió, dónde y en qué estado.

    Es lo que hace seguro reintentar. Sin él, un reintento tras un fallo parcial
    republica en las redes que sí habían funcionado.
    """

    @abstractmethod
    async def ensure_post(self, post_id: str, body_hash: str) -> None:
        pass

    @abstractmethod
    async def get_deliveries(self, post_id: str) -> dict[Network, PublishResult]:
        pass

    @abstractmethod
    async def record_delivery(self, post_id: str, result: PublishResult) -> None:
        """Upsert por (post_id, network).

        Se llama también con `PENDING`, en cuanto la subida arranca: guardar ahí el
        `remote_ref` es lo que permite reanudar un video ya transferido en vez de resubirlo.
        """
