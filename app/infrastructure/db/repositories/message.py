import uuid
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.domain.ports import repositories
from app.domain.models import message as domain_models
from app.infrastructure.db.models import message as db_models


def _to_domain(m: db_models.Message) -> domain_models.Message:
    return domain_models.Message(
        id=m.id,
        user_id=m.user_id,
        type=m.type,
        content=m.content,
        direction=m.direction,
        channel=m.channel,
        metadata=m.metadata_info,
        timestamp=m.timestamp,
        external_message_id=m.external_message_id,
    )


class PostgresMessageRepository(repositories.MessageRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, message: domain_models.MessageBase) -> domain_models.Message:
        db_message = db_models.Message(
            user_id=message.user_id,
            type=message.type,
            content=message.content,
            direction=message.direction,
            channel=message.channel,
            metadata_info=message.metadata,
            external_message_id=message.external_message_id,
        )
        self.session.add(db_message)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_message)
        return _to_domain(db_message)

    async def get_by_id(self, message_id: uuid.UUID) -> Optional[domain_models.Message]:
        result = await self.session.execute(
            select(db_models.Message).where(db_models.Message.id == message_id)
        )
        db_message = result.scalar_one_or_none()
        return _to_domain(db_message) if db_message else None

    async def get_by_external_message_id(self, external_message_id: str) -> Optional[domain_models.Message]:
        result = await self.session.execute(
            select(db_models.Message).where(db_models.Message.external_message_id == external_message_id)
        )
        db_message = result.scalar_one_or_none()
        return _to_domain(db_message) if db_message else None

    async def get_last_messages(self, user_id: uuid.UUID, limit: int = 5) -> List[domain_models.Message]:
        result = await self.session.execute(
            select(db_models.Message)
            .where(db_models.Message.user_id == user_id)
            .order_by(db_models.Message.timestamp.desc())
            .limit(limit)
        )
        return [_to_domain(m) for m in result.scalars().all()]
