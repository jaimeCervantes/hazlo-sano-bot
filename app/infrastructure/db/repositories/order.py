import uuid
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from app.domain.ports import repositories
from app.domain.models import order as domain_models
from app.infrastructure.db.models import order as db_models

class PostgresOrderRepository(repositories.OrderRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, order: domain_models.OrderBase) -> domain_models.Order:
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
        return domain_models.Order(
            id=db_order.id,
            user_id=db_order.user_id,
            items=db_order.items,
            total=db_order.total,
            status=db_order.status,
            created_at=db_order.created_at
        )

    async def get_active_order(self, user_id: uuid.UUID) -> Optional[domain_models.Order]:
        stmt = select(db_models.Order).where(
            db_models.Order.user_id == user_id,
            db_models.Order.status == domain_models.OrderStatus.DRAFT
        ).order_by(db_models.Order.created_at.desc()).limit(1)
        
        result = await self.session.execute(stmt)
        db_order = result.scalar_one_or_none()
        
        if db_order:
            return domain_models.Order(
                id=db_order.id,
                user_id=db_order.user_id,
                items=db_order.items,
                total=db_order.total,
                status=db_order.status,
                created_at=db_order.created_at
            )
        return None

    async def update(self, order: domain_models.Order) -> domain_models.Order:
        stmt = update(db_models.Order).where(db_models.Order.id == order.id).values(
            items=order.items,
            total=order.total,
            status=order.status
        ).returning(db_models.Order)
        
        result = await self.session.execute(stmt)
        db_order = result.scalar_one()
        await self.session.flush()
        await self.session.commit()
        
        return domain_models.Order(
            id=db_order.id,
            user_id=db_order.user_id,
            items=db_order.items,
            total=db_order.total,
            status=db_order.status,
            created_at=db_order.created_at
        )
