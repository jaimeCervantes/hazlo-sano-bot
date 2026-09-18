import json
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infrastructure.clients.gemini import GeminiIntentResolver
from app.infrastructure.clients.prompts.hazlo_sano import HazloSanoPromptProvider
from app.infrastructure.db.models.ai_log import AiTrainingLog
from app.infrastructure.db.models.base import Base
from app.infrastructure.db.models.user import User
from app.infrastructure.db.repositories.ai_log import PostgresAiTrainingLogRepository


@pytest.mark.asyncio
async def test_gemini_resolver_logs_to_db():
    # Setup in-memory SQLite for testing
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        # Only create the tables this test needs (avoids PostGIS types unsupported by SQLite)
        await conn.run_sync(
            lambda sync_conn: Base.metadata.create_all(sync_conn, tables=[User.__table__, AiTrainingLog.__table__])
        )

    AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

    async with AsyncSessionLocal() as session:
        ai_log_repo = PostgresAiTrainingLogRepository(session)
        prompt_provider = HazloSanoPromptProvider()
        resolver = GeminiIntentResolver(
            api_key="fake_key", prompt_provider=prompt_provider, ai_training_log_repo=ai_log_repo
        )

        # Mock Gemini Client
        mock_response = MagicMock()
        mock_response.text = json.dumps(
            {
                "intent": "Greeting",
                "confidence": 0.95,
                "entities": {},
                "response_text": "¡Hola! ¿En qué puedo ayudarte?",
            }
        )
        mock_response.usage_metadata = MagicMock()
        mock_response.usage_metadata.total_token_count = 100

        resolver.client = MagicMock()
        resolver.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        # Call resolve
        user_query = "Hola bot"
        test_user_id = str(uuid.uuid4())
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


@pytest.mark.asyncio
async def test_gemini_resolver_parses_seeks_product():
    """docs/features/product-vs-advice-intent.md: seeks_product es una señal aparte del intent."""
    prompt_provider = HazloSanoPromptProvider()
    resolver = GeminiIntentResolver(
        api_key="fake_key", prompt_provider=prompt_provider, ai_training_log_repo=AsyncMock()
    )

    mock_response = MagicMock()
    mock_response.text = json.dumps(
        {
            "intent": "Natural and nutritious food",
            "confidence": 0.98,
            "entities": {},
            "seeks_product": True,
            "response_text": "¡Claro! Buscando huevo cerca de ti.",
        }
    )
    resolver.client = MagicMock()
    resolver.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

    result = await resolver.resolve("Quiero comer algo con huevos, tienes algo?")

    assert result.intent == "Natural and nutritious food"
    assert result.seeks_product is True


@pytest.mark.asyncio
async def test_gemini_resolver_defaults_seeks_product_to_false_when_missing():
    """Una respuesta vieja del LLM (sin el campo) no debe romper el parseo."""
    prompt_provider = HazloSanoPromptProvider()
    resolver = GeminiIntentResolver(
        api_key="fake_key", prompt_provider=prompt_provider, ai_training_log_repo=AsyncMock()
    )

    mock_response = MagicMock()
    mock_response.text = json.dumps(
        {"intent": "Greeting", "confidence": 0.9, "entities": {}, "response_text": "¡Hola!"}
    )
    resolver.client = MagicMock()
    resolver.client.aio.models.generate_content = AsyncMock(return_value=mock_response)

    result = await resolver.resolve("Hola")

    assert result.seeks_product is False
