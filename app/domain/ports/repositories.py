import uuid
from abc import ABC, abstractmethod
from typing import Any

from app.domain.models.ai_log import AiTrainingLog
from app.domain.models.message import Message, MessageBase
from app.domain.models.order import Order, OrderBase
from app.domain.models.product import Product
from app.domain.models.prompt import Prompt
from app.domain.models.user import User, UserBase


class UserRepository(ABC):
    @abstractmethod
    async def get_by_external_id(self, external_id: str) -> User | None:
        pass

    @abstractmethod
    async def create(self, user: UserBase) -> User:
        pass

    @abstractmethod
    async def update_location(self, user_id: uuid.UUID, latitude: float, longitude: float) -> User:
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
    async def get_last_messages(self, user_id: uuid.UUID, limit: int = 5) -> list[Message]:
        pass


class OrderRepository(ABC):
    @abstractmethod
    async def create(self, order: OrderBase) -> Order:
        pass

    @abstractmethod
    async def get_active_order(self, user_id: uuid.UUID) -> Order | None:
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
        user_id: uuid.UUID,
        intent: str,
        query: str | None = None,
        message_id: uuid.UUID | None = None,
        product_ids: list[uuid.UUID] | None = None,
    ) -> Any:
        pass

    @abstractmethod
    async def get_last_by_user(self, user_id: uuid.UUID) -> Any:
        pass

    @abstractmethod
    async def add_product_ids(self, recommendation_id: uuid.UUID, product_ids: list[uuid.UUID]) -> None:
        pass


class PromptRepository(ABC):
    @abstractmethod
    async def get_by_name(self, name: str) -> Prompt | None:
        pass

    @abstractmethod
    async def create(self, prompt: Prompt) -> Prompt:
        pass
