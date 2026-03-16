import uuid
from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any
from app.domain.models.user import User, UserBase
from app.domain.models.message import Message, MessageBase
from app.domain.models.order import Order, OrderBase
from app.domain.models.product import Product
from app.domain.models.ai_log import AiTrainingLog

class UserRepository(ABC):
    @abstractmethod
    async def get_by_external_id(self, external_id: str) -> Optional[User]:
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
    async def get_by_id(self, message_id: uuid.UUID) -> Optional[Message]:
        pass

    @abstractmethod
    async def get_by_external_message_id(self, external_message_id: str) -> Optional[Message]:
        pass
    
    @abstractmethod
    async def get_last_messages(self, user_id: uuid.UUID, limit: int = 5) -> List[Message]:
        pass

class OrderRepository(ABC):
    @abstractmethod
    async def create(self, order: OrderBase) -> Order:
        pass

    @abstractmethod
    async def get_active_order(self, user_id: uuid.UUID) -> Optional[Order]:
        pass
    
    @abstractmethod
    async def update(self, order: Order) -> Order:
        pass

class ProductRepository(ABC):
    @abstractmethod
    async def get_all(self) -> List[Product]:
        pass
    
    @abstractmethod
    async def get_by_id(self, product_id: uuid.UUID) -> Optional[Product]:
        pass

    @abstractmethod
    async def get_by_category(self, category: str) -> List[Product]:
        pass

    @abstractmethod
    async def create(self, product: Product) -> Product:
        pass

    @abstractmethod
    async def update(self, product: Product) -> Product:
        pass

    @abstractmethod
    async def search_semantic(self, embedding: List[float], limit: int = 5, threshold: Optional[float] = None) -> List[Product]:
        """Search products using vector similarity."""
        pass

    @abstractmethod
    async def search_semantic_near(
        self, embedding: List[float], latitude: float, longitude: float,
        radius_m: int = 10000, limit: int = 5, threshold: Optional[float] = None
    ) -> List[Product]:
        """Search products using vector similarity, filtered to sellers with branches within radius_m metres."""
        pass

class AiTrainingLogRepository(ABC):
    @abstractmethod
    async def create(self, log: AiTrainingLog) -> AiTrainingLog:
        pass

    @abstractmethod
    async def update(self, log: AiTrainingLog) -> AiTrainingLog:
        pass
