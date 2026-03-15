import pytest
import uuid
import json
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select

from app.infrastructure.db.models.base import Base
from app.infrastructure.db.models.ai_log import AiTrainingLog
from app.infrastructure.db.models.user import User
from app.infrastructure.clients.gemini import GeminiIntentResolver
from app.infrastructure.db.repositories.ai_log import PostgresAiTrainingLogRepository
from app.domain.models.ai_log import AiTrainingLog as AiTrainingLogEntity
from app.infrastructure.clients.prompts.hazlo_sano import HazloSanoPromptProvider

@pytest.mark.asyncio
async def test_gemini_resolver_logs_to_db():
    # Setup in-memory SQLite for testing
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        # Only create the tables this test needs (avoids PostGIS types unsupported by SQLite)
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=[User.__table__, AiTrainingLog.__table__]))
    
    AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)
    
    async with AsyncSessionLocal() as session:
        ai_log_repo = PostgresAiTrainingLogRepository(session)
        prompt_provider = HazloSanoPromptProvider()
        resolver = GeminiIntentResolver(
            api_key="fake_key", 
            prompt_provider=prompt_provider,
            ai_training_log_repo=ai_log_repo
        )
        
        # Mock Gemini Client
        mock_response = MagicMock()
        mock_response.text = json.dumps({
            "intent": "Greeting",
            "confidence": 0.95,
            "entities": {},
            "response_text": "¡Hola! ¿En qué puedo ayudarte?"
        })
        mock_response.usage_metadata = MagicMock()
        mock_response.usage_metadata.total_token_count = 100
        
        resolver.client = MagicMock()
        resolver.client.aio.models.generate_content = AsyncMock(return_value=mock_response)
        
        # Call resolve
        user_query = "Hola bot"
        test_user_id = uuid.uuid4()
        result = await resolver.resolve(user_query, context={"user_id": test_user_id})
        
        # Verify result
        assert result.intent == "Greeting"
        assert result.response_text == "¡Hola! ¿En qué puedo ayudarte?"
        
        # Verify DB record
        stmt = select(AiTrainingLog)
        db_result = await session.execute(stmt)
        logs = db_result.scalars().all()
        
        assert len(logs) == 1
        assert logs[0].user_query == user_query
        assert logs[0].response_text == "¡Hola! ¿En qué puedo ayudarte?"
        assert logs[0].tokens_used == 100
        assert logs[0].user_id == test_user_id
        
    await engine.dispose()
