import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from app.domain.models import user as user_models
from app.domain.models import order as order_models
from app.domain.models import product as product_models
from app.domain.models import intent as intent_models
from app.domain.models.message import IncomingMessage, MessageChannel
from app.use_cases.messages import MessageUseCases
from app.infrastructure.clients.gemini import GeminiIntentResolver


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

    # Data
    user = user_models.User(id=1, external_id="123", name="Test User", created_at=datetime.now())
    mock_user_repo.get_by_external_id.return_value = user

    product = product_models.Product(id="p1", name="Jugo Verde", price=50.0)
    mock_product_repo.get_all.return_value = [product]
    mock_product_repo.search_semantic.return_value = [product]

    mock_order_repo.get_active_order.return_value = None

    new_order = order_models.Order(
        id=100, user_id=1, items=[], total=0.0,
        status=order_models.OrderStatus.DRAFT,
        created_at=user.created_at
    )
    mock_order_repo.create.return_value = new_order

    mock_message_repo.get_last_messages.return_value = []
    mock_message_repo.create.return_value = MagicMock(
        id=1, content="Quiero 2 jugos verdes"
    )

    mock_intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Order food",
        confidence=0.9,
        entities={"product_name": "Jugo Verde", "quantity": 2},
        response_text="AI suggested response"
    )

    use_case = MessageUseCases(
        mock_message_repo, mock_user_repo, mock_messaging,
        mock_intent_resolver, mock_product_repo, mock_order_repo,
        mock_embedding_service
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
    mock_user_repo.get_by_external_id.assert_awaited()
    mock_product_repo.search_semantic.assert_awaited()
    mock_intent_resolver.resolve.assert_awaited()
    assert mock_order_repo.create.called
    assert mock_order_repo.update.called

    updated_order = mock_order_repo.update.call_args[0][0]
    assert len(updated_order.items) == 1
    assert updated_order.items[0]["name"] == "Jugo Verde"
    assert updated_order.items[0]["quantity"] == 2
    assert updated_order.total == 100.0

    mock_messaging.send_message.assert_awaited()
    sent_text = mock_messaging.send_message.call_args[0][1]
    assert "Agregado: 2x Jugo Verde" in sent_text


@pytest.mark.asyncio
async def test_gemini_resolver_mock_call():
    pass
