from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update
import uuid
from app.domain.ports import repositories
from app.domain.models import ai_log as domain_models
from app.infrastructure.db.models import ai_log as db_models

class PostgresAiTrainingLogRepository(repositories.AiTrainingLogRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, log: domain_models.AiTrainingLog) -> domain_models.AiTrainingLog:
        db_log = db_models.AiTrainingLog(
            id=uuid.UUID(log.id) if isinstance(log.id, str) else log.id,
            user_id=log.user_id,
            user_query=log.user_query,
            prompt_used=log.prompt_used,
            model_name=log.model_name,
            ai_response_json=log.raw_response,
            response_text=log.response_text,
            corrected_response=log.corrected_response,
            is_reviewed=log.is_reviewed,
            is_good=log.is_good,
            latency_ms=log.latency_ms,
            tokens_used=log.tokens_used
        )
        self.session.add(db_log)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(db_log)
        
        return domain_models.AiTrainingLog(
            id=str(db_log.id),
            user_id=db_log.user_id,
            user_query=db_log.user_query,
            prompt_used=db_log.prompt_used,
            model_name=db_log.model_name,
            raw_response=db_log.ai_response_json,
            response_text=db_log.response_text,
            corrected_response=db_log.corrected_response,
            is_reviewed=db_log.is_reviewed,
            is_good=db_log.is_good,
            latency_ms=db_log.latency_ms,
            tokens_used=db_log.tokens_used,
            created_at=db_log.created_at
        )

    async def update(self, log: domain_models.AiTrainingLog) -> domain_models.AiTrainingLog:
        stmt = update(db_models.AiTrainingLog).where(db_models.AiTrainingLog.id == uuid.UUID(log.id)).values(
            corrected_response=log.corrected_response,
            is_reviewed=log.is_reviewed,
            is_good=log.is_good
        ).returning(db_models.AiTrainingLog)
        
        result = await self.session.execute(stmt)
        db_log = result.scalar_one()
        await self.session.flush()
        await self.session.commit()
        
        return domain_models.AiTrainingLog(
            id=str(db_log.id),
            user_id=db_log.user_id,
            user_query=db_log.user_query,
            prompt_used=db_log.prompt_used,
            model_name=db_log.model_name,
            raw_response=db_log.ai_response_json,
            response_text=db_log.response_text,
            corrected_response=db_log.corrected_response,
            is_reviewed=db_log.is_reviewed,
            is_good=db_log.is_good,
            latency_ms=db_log.latency_ms,
            tokens_used=db_log.tokens_used,
            created_at=db_log.created_at
        )
