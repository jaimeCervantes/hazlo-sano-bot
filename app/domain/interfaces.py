from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any
from app.domain import entities

class MessageRepository(ABC):
    @abstractmethod
    async def create(self, message: entities.Message) -> entities.Message:
        pass
    
    @abstractmethod
    async def get_by_id(self, message_id: int) -> Optional[entities.Message]:
        pass

    @abstractmethod
    async def get_by_whatsapp_id(self, whatsapp_id: str) -> Optional[entities.Message]:
        pass

class UserRepository(ABC):
    @abstractmethod
    async def get_by_phone(self, phone_number: str) -> Optional[entities.User]:
        pass
        
    @abstractmethod
    async def create(self, user: entities.User) -> entities.User:
        pass

class OrderRepository(ABC):
    @abstractmethod
    async def create(self, order: entities.Order) -> entities.Order:
        pass

    @abstractmethod
    async def get_active_order(self, user_id: int) -> Optional[entities.Order]:
        pass
    
    @abstractmethod
    async def update(self, order: entities.Order) -> entities.Order:
        pass

class ProductRepository(ABC):
    @abstractmethod
    async def get_all(self) -> List[entities.Product]:
        pass
    
    @abstractmethod
    async def get_by_id(self, product_id: str) -> Optional[entities.Product]:
        pass

class WhatsAppService(ABC):
    @abstractmethod
    async def send_message(self, to: str, content: str) -> bool:
        pass

class IntentResolver(ABC):
    @abstractmethod
    async def resolve(self, text: str, context: Optional[Dict[str, Any]] = None) -> entities.IntentResult:
        """Resolve user intent and return a structured result."""
        pass
