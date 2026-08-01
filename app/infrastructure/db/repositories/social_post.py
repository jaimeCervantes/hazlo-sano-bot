from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.domain.models.social_post import Network, PublishResult, PublishStatus
from app.domain.ports import repositories
from app.infrastructure.db.models import social_post as db_models


class PostgresSocialPostRepository(repositories.SocialPostRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def ensure_post(self, post_id: str, body_hash: str) -> None:
        stmt = (
            insert(db_models.SocialPost)
            .values(id=post_id, body_hash=body_hash)
            .on_conflict_do_update(index_elements=["id"], set_={"body_hash": body_hash})
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def get_deliveries(self, post_id: str) -> dict[Network, PublishResult]:
        stmt = select(db_models.SocialPostDelivery).where(db_models.SocialPostDelivery.post_id == post_id)
        rows = (await self.session.execute(stmt)).scalars().all()

        return {
            Network(row.network): PublishResult(
                network=Network(row.network),
                status=PublishStatus(row.status),
                remote_ref=row.remote_ref,
                remote_url=row.remote_url,
                error=row.error,
            )
            for row in rows
        }

    async def record_delivery(self, post_id: str, result: PublishResult) -> None:
        values = {
            "post_id": post_id,
            "network": result.network.value,
            "status": result.status.value,
            "remote_ref": result.remote_ref,
            "remote_url": result.remote_url,
            "error": result.error,
        }
        stmt = insert(db_models.SocialPostDelivery).values(**values)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_social_post_deliveries_post_network",
            set_={
                "status": stmt.excluded.status,
                # `remote_ref` solo se sobreescribe si el nuevo intento trae uno. Al reanudar
                # una consulta de estado, el adaptador devuelve el resultado final sin repetir
                # la referencia, y perderla dejaría el video huérfano: subido pero irrecuperable.
                "remote_ref": func.coalesce(stmt.excluded.remote_ref, db_models.SocialPostDelivery.remote_ref),
                "remote_url": stmt.excluded.remote_url,
                "error": stmt.excluded.error,
                "attempted_at": func.now(),
            },
        )
        await self.session.execute(stmt)
        await self.session.commit()
