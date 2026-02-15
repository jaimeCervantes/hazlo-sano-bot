from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from app.domain import interfaces, entities
from app.infrastructure import models as db_models

class PostgresUserRepository(interfaces.UserRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_phone(self, phone_number: str) -> Optional[entities.User]:
        result = await self.session.execute(select(db_models.User).where(db_models.User.phone_number == phone_number))
        db_user = result.scalar_one_or_none()
        if db_user:
            return entities.User(
                id=db_user.id,
                phone_number=db_user.phone_number,
                name=db_user.name,
                created_at=db_user.created_at
            )
        return None

    async def create(self, user: entities.UserBase) -> entities.User:
        db_user = db_models.User(phone_number=user.phone_number, name=user.name)
        self.session.add(db_user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_user)
        return entities.User(
                id=db_user.id,
                phone_number=db_user.phone_number,
                name=db_user.name,
                created_at=db_user.created_at
            )

class PostgresMessageRepository(interfaces.MessageRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, message: entities.MessageBase) -> entities.Message:
        db_message = db_models.Message(
            user_id=message.user_id,
            type=message.type,
            content=message.content,
            direction=message.direction,
            metadata_info=message.metadata,
            whatsapp_id=message.whatsapp_id
        )
        self.session.add(db_message)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_message)
        
        return entities.Message(
            id=db_message.id,
            user_id=db_message.user_id,
            type=db_message.type,
            content=db_message.content,
            direction=db_message.direction,
            metadata=db_message.metadata_info,
            timestamp=db_message.timestamp,
            whatsapp_id=db_message.whatsapp_id
        )

    async def get_by_id(self, message_id: int) -> Optional[entities.Message]:
        result = await self.session.execute(select(db_models.Message).where(db_models.Message.id == message_id))
        db_message = result.scalar_one_or_none()
        if db_message:
             return entities.Message(
                id=db_message.id,
                user_id=db_message.user_id,
                type=db_message.type,
                content=db_message.content,
                direction=db_message.direction,
                metadata=db_message.metadata_info,
                timestamp=db_message.timestamp,
                whatsapp_id=db_message.whatsapp_id
            )
        return None

    async def get_by_whatsapp_id(self, whatsapp_id: str) -> Optional[entities.Message]:
        result = await self.session.execute(select(db_models.Message).where(db_models.Message.whatsapp_id == whatsapp_id))
        db_message = result.scalar_one_or_none()
        if db_message:
             return entities.Message(
                id=db_message.id,
                user_id=db_message.user_id,
                type=db_message.type,
                content=db_message.content,
                direction=db_message.direction,
                metadata=db_message.metadata_info,
                timestamp=db_message.timestamp,
                whatsapp_id=db_message.whatsapp_id
            )
        return None

    async def get_last_messages(self, user_id: int, limit: int = 5) -> List[entities.Message]:
        result = await self.session.execute(select(db_models.Message).where(db_models.Message.user_id == user_id).order_by(db_models.Message.timestamp.desc()).limit(limit))
        db_messages = result.scalars().all()
        return [
            entities.Message(
                id=m.id,
                user_id=m.user_id,
                type=m.type,
                content=m.content,
                direction=m.direction,
                metadata=m.metadata_info,
                timestamp=m.timestamp
            ) for m in db_messages
        ]

class PostgresOrderRepository(interfaces.OrderRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, order: entities.OrderBase) -> entities.Order:
        db_order = db_models.Order(
            user_id=order.user_id,
            items=order.items,
            total=order.total,
            status=order.status
        )
        self.session.add(db_order)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_order)
        return entities.Order(
            id=db_order.id,
            user_id=db_order.user_id,
            items=db_order.items,
            total=db_order.total,
            status=db_order.status,
            created_at=db_order.created_at
        )

    async def get_active_order(self, user_id: int) -> Optional[entities.Order]:
        # Active order means not finished (e.g. DRAFT or PENDING, but usually DRAFT for ongoing modification)
        # Assuming DRAFT is the state where we add items.
        stmt = select(db_models.Order).where(
            db_models.Order.user_id == user_id,
            db_models.Order.status == entities.OrderStatus.DRAFT
        ).order_by(db_models.Order.created_at.desc()).limit(1)
        
        result = await self.session.execute(stmt)
        db_order = result.scalar_one_or_none()
        
        if db_order:
            return entities.Order(
                id=db_order.id,
                user_id=db_order.user_id,
                items=db_order.items,
                total=db_order.total,
                status=db_order.status,
                created_at=db_order.created_at
            )
        return None

    async def update(self, order: entities.Order) -> entities.Order:
        stmt = update(db_models.Order).where(db_models.Order.id == order.id).values(
            items=order.items,
            total=order.total,
            status=order.status
        ).returning(db_models.Order)
        
        result = await self.session.execute(stmt)
        db_order = result.scalar_one()
        await self.session.flush()
        await self.session.commit()
        
        return entities.Order(
            id=db_order.id,
            user_id=db_order.user_id,
            items=db_order.items,
            total=db_order.total,
            status=db_order.status,
            created_at=db_order.created_at
        )

class PostgresProductRepository(interfaces.ProductRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self) -> List[entities.Product]:
        result = await self.session.execute(select(db_models.Product).where(db_models.Product.is_available == True))
        db_products = result.scalars().all()
        return [
            entities.Product(
                id=p.id,
                name=p.name,
                price=p.price,
                is_available=p.is_available,
                description=p.description
            ) for p in db_products
        ]

    async def get_by_id(self, product_id: str) -> Optional[entities.Product]:
        result = await self.session.execute(select(db_models.Product).where(db_models.Product.id == product_id))
        db_product = result.scalar_one_or_none()
        if db_product:
            return entities.Product(
                id=db_product.id,
                name=db_product.name,
                price=db_product.price,
                is_available=db_product.is_available,
                description=db_product.description
            )
        return None
