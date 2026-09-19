import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.ports import repositories
from app.infrastructure.db.models import recommendation as db_models


class PostgresRecommendationRepository(repositories.RecommendationRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: str,
        intent: str,
        query: str | None = None,
        message_id: uuid.UUID | None = None,
        product_ids: list[uuid.UUID] | None = None,
        accepted: bool = True,
    ) -> db_models.ProductRecommendation:
        db_rec = db_models.ProductRecommendation(
            user_id=user_id,
            intent=intent,
            query=query,
            message_id=message_id,
            product_ids=[str(pid) for pid in (product_ids or [])],
            accepted_at=datetime.now(UTC) if accepted else None,
        )
        self.session.add(db_rec)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_rec)
        return db_rec

    async def get_last_by_user(self, user_id: str) -> db_models.ProductRecommendation | None:
        stmt = (
            select(db_models.ProductRecommendation)
            .where(db_models.ProductRecommendation.user_id == user_id)
            .order_by(db_models.ProductRecommendation.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def add_product_ids(self, recommendation_id: uuid.UUID, product_ids: list[uuid.UUID]) -> None:
        rec = await self.session.get(db_models.ProductRecommendation, recommendation_id)
        if rec:
            unique_ids = set(rec.product_ids)
            for pid in product_ids:
                unique_ids.add(str(pid))
            rec.product_ids = list(unique_ids)
            await self.session.flush()
            await self.session.commit()

    async def mark_accepted(self, recommendation_id: uuid.UUID) -> None:
        rec = await self.session.get(db_models.ProductRecommendation, recommendation_id)
        # La primera aceptación es la que cuenta: la fecha dice cuándo se pidió el catálogo, no
        # cuándo se volvió a buscar dentro de la misma sesión.
        if rec and rec.accepted_at is None:
            rec.accepted_at = datetime.now(UTC)
            await self.session.flush()
            await self.session.commit()
