from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.domain.ports import repositories
from app.domain.models import message as domain_models
from app.infrastructure.db.models import message as db_models

class PostgresMessageRepository(repositories.MessageRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, message: domain_models.MessageBase) -> domain_models.Message:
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
        
        return domain_models.Message(
            id=db_message.id,
            user_id=db_message.user_id,
            type=db_message.type,
            content=db_message.content,
            direction=db_message.direction,
            metadata=db_message.metadata_info,
            timestamp=db_message.timestamp,
            whatsapp_id=db_message.whatsapp_id
        )

    async def get_by_id(self, message_id: int) -> Optional[domain_models.Message]:
        result = await self.session.execute(select(db_models.Message).where(db_models.Message.id == message_id))
        db_message = result.scalar_one_or_none()
        if db_message:
             return domain_models.Message(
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

    async def get_by_whatsapp_id(self, whatsapp_id: str) -> Optional[domain_models.Message]:
        result = await self.session.execute(select(db_models.Message).where(db_models.Message.whatsapp_id == whatsapp_id))
        db_message = result.scalar_one_or_none()
        if db_message:
             return domain_models.Message(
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

    async def get_last_messages(self, user_id: int, limit: int = 5) -> List[domain_models.Message]:
        result = await self.session.execute(select(db_models.Message).where(db_models.Message.user_id == user_id).order_by(db_models.Message.timestamp.desc()).limit(limit))
        db_messages = result.scalars().all()
        return [
            domain_models.Message(
                id=m.id,
                user_id=m.user_id,
                type=m.type,
                content=m.content,
                direction=m.direction,
                metadata=m.metadata_info,
                timestamp=m.timestamp
            ) for m in db_messages
        ]
