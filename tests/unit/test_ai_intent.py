import uuid
from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from app.domain.models import intent as intent_models
from app.domain.models import message as message_models
from app.domain.models import product as product_models
from app.domain.models import user as user_models
from app.domain.models.message import IncomingMessage, MessageChannel
from app.use_cases.messages import MessageUseCases


@pytest.mark.asyncio
async def test_message_use_case_add_item_intent():
    # Mocks
    mock_message_repo = AsyncMock()
    mock_user_repo = AsyncMock()
    mock_messaging = AsyncMock()
    mock_intent_resolver = AsyncMock()
    mock_product_repo = AsyncMock()
    mock_order_repo = AsyncMock()
    mock_embedding_service = AsyncMock()
    mock_embedding_service.generate_embedding.return_value = [0.0] * 768

    # No existing message (no duplicate)
    mock_message_repo.get_by_external_message_id.return_value = None

    # Mock message repo for get_last_messages used in context
    # Needs at least 2 messages for the rich follow-up condition (> 1)
    test_user_id = str(uuid.uuid4())
    mock_message_repo.get_last_messages.return_value = [
        message_models.Message(
            id=uuid.uuid4(),
            user_id=test_user_id,
            type="text",
            content="msg 1",
            direction="incoming",
            channel="whatsapp",
            timestamp=datetime.now(),
        ),
        message_models.Message(
            id=uuid.uuid4(),
            user_id=test_user_id,
            type="text",
            content="msg 2",
            direction="outgoing",
            channel="whatsapp",
            timestamp=datetime.now(),
        ),
    ]

    # Data
    user = user_models.User(id=test_user_id, external_id="123", name="Test User", created_at=datetime.now())
    mock_user_repo.get_by_external_id.return_value = user

    product = product_models.Product(id=uuid.uuid4(), name="Jugo Verde", price=50.0)
    mock_product_repo.search_semantic.return_value = [product]

    mock_intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Find product or service",
        confidence=0.9,
        entities={"product_name": "Jugo Verde", "quantity": 2},
        response_text="AI suggested response",
    )

    use_case = MessageUseCases(
        mock_message_repo,
        mock_user_repo,
        mock_messaging,
        mock_intent_resolver,
        mock_product_repo,
        mock_order_repo,
        mock_embedding_service,
        AsyncMock(),
    )

    incoming = IncomingMessage(
        channel=MessageChannel.WHATSAPP,
        sender_id="123",
        sender_name="Test User",
        text="Quiero 2 jugos verdes",
        external_message_id="test_wam_id",
    )

    await use_case.handle(incoming)

    # Assertions
    mock_user_repo.get_by_external_id.assert_awaited_with("123")

    # search_semantic is called once for rich multimedia follow-up
    # (the first call for context is currently disabled in MessageUseCases)
    assert mock_product_repo.search_semantic.call_count == 1

    mock_intent_resolver.resolve.assert_awaited()

    # docs/features/product-vs-advice-intent.md: un pedido de producto responde SOLO con
    # productos, sin anteponer el texto de consejo del LLM.
    mock_messaging.send_message.assert_not_awaited()

    # Should send the product message since intent is 'Find product or service' and product is found
    mock_messaging.send_product_message.assert_awaited_with("123", product)

    # Verify that messages were created: 1 incoming, 1 outgoing product message
    assert mock_message_repo.create.call_count == 2


@pytest.mark.asyncio
async def test_gemini_resolver_mock_call():
    pass
