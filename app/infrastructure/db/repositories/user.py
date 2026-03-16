import uuid
from typing import Optional
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.domain.ports import repositories
from app.domain.models import user as domain_models
from app.infrastructure.db.models import user as db_models


class PostgresUserRepository(repositories.UserRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    def _to_domain(self, db_user: db_models.User) -> domain_models.User:
        return domain_models.User(
            id=db_user.id,
            external_id=db_user.external_id,
            name=db_user.name,
            last_latitude=db_user.last_latitude,
            last_longitude=db_user.last_longitude,
            location_updated_at=db_user.location_updated_at,
            created_at=db_user.created_at,
        )

    async def get_by_external_id(self, external_id: str) -> Optional[domain_models.User]:
        result = await self.session.execute(
            select(db_models.User).where(db_models.User.external_id == external_id)
        )
        db_user = result.scalar_one_or_none()
        if db_user:
            return self._to_domain(db_user)
        return None

    async def create(self, user: domain_models.UserBase) -> domain_models.User:
        db_user = db_models.User(external_id=user.external_id, name=user.name)
        self.session.add(db_user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_user)
        return self._to_domain(db_user)

    async def update_location(self, user_id: uuid.UUID, latitude: float, longitude: float) -> domain_models.User:
        result = await self.session.execute(
            select(db_models.User).where(db_models.User.id == user_id)
        )
        db_user = result.scalar_one_or_none()
        if not db_user:
            raise ValueError(f"User with id {user_id} not found")
        db_user.last_latitude = latitude
        db_user.last_longitude = longitude
        db_user.location_updated_at = datetime.now(timezone.utc)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_user)
        return self._to_domain(db_user)
