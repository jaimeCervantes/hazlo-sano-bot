from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.domain.ports import repositories
from app.domain.models import user as domain_models
from app.infrastructure.db.models import user as db_models

class PostgresUserRepository(repositories.UserRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_phone(self, phone_number: str) -> Optional[domain_models.User]:
        result = await self.session.execute(select(db_models.User).where(db_models.User.phone_number == phone_number))
        db_user = result.scalar_one_or_none()
        if db_user:
            return domain_models.User(
                id=db_user.id,
                phone_number=db_user.phone_number,
                name=db_user.name,
                created_at=db_user.created_at
            )
        return None

    async def create(self, user: domain_models.UserBase) -> domain_models.User:
        db_user = db_models.User(phone_number=user.phone_number, name=user.name)
        self.session.add(db_user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_user)
        return domain_models.User(
                id=db_user.id,
                phone_number=db_user.phone_number,
                name=db_user.name,
                created_at=db_user.created_at
            )
