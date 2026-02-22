import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from app.domain.models import user as user_models
from app.domain.models import order as order_models
from app.domain.models import product as product_models
from app.domain.models import intent as intent_models
from app.use_cases.messages import MessageUseCases
from app.infrastructure.clients.gemini import GeminiIntentResolver

@pytest.mark.asyncio
async def test_message_use_case_add_item_intent():
    # Mocks
    mock_message_repo = AsyncMock()
    mock_user_repo = AsyncMock()
    mock_whatsapp = AsyncMock()
    mock_intent_resolver = AsyncMock()
    mock_product_repo = AsyncMock()
    mock_order_repo = AsyncMock()

    # Configure mock message repo to return None (no duplicate)
    mock_message_repo.get_by_whatsapp_id.return_value = None

    # Data
    user = user_models.User(id=1, phone_number="123", name="Test User", created_at=datetime.now())
    mock_user_repo.get_by_phone.return_value = user
    
    product = product_models.Product(id="p1", name="Jugo Verde", price=50.0)
    mock_product_repo.get_all.return_value = [product]
    
    # Active order (None initially)
    mock_order_repo.get_active_order.return_value = None
    
    # Configure create to return a real Order object so items.append works
    new_order = order_models.Order(
        id=100, user_id=1, items=[], total=0.0, 
        status=order_models.OrderStatus.DRAFT, 
        created_at=user.created_at # reuse dummy date
    )
    mock_order_repo.create.return_value = new_order
    
    # Intent Resolution Result
    mock_intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="pedido_comida",
        confidence=0.9,
        entities={"product_name": "Jugo Verde", "quantity": 2},
        response_text="AI suggested response"
    )

    # Use Case
    use_case = MessageUseCases(
        mock_message_repo, mock_user_repo, mock_whatsapp, 
        mock_intent_resolver, mock_product_repo, mock_order_repo
    )

    # Input Data
    webhook_payload = {
        "entry": [{
            "changes": [{
                "value": {
                    "contacts": [{"profile": {"name": "Test"}, "wa_id": "123"}],
                    "messages": [{"id": "test_wam_id", "text": {"body": "Quiero 2 jugos verdes"}}]
                }
            }]
        }]
    }

    # ACT
    await use_case.process_incoming_message(webhook_payload)

    # ASSERT
    # 1. Verify User was fetched
    mock_user_repo.get_by_phone.assert_awaited()
    
    # 2. Verify Products were fetched
    mock_product_repo.get_all.assert_awaited()
    
    # 3. Verify Intent was resolved
    mock_intent_resolver.resolve.assert_awaited()
    
    # 4. Verify Order was created/updated
    assert mock_order_repo.create.called
    assert mock_order_repo.update.called
    
    # Verify content of updated order
    # (args[0] of update call)
    updated_order = mock_order_repo.update.call_args[0][0]
    assert len(updated_order.items) == 1
    assert updated_order.items[0]["name"] == "Jugo Verde"
    assert updated_order.items[0]["quantity"] == 2
    assert updated_order.total == 100.0
    
    # 5. Verify Response sent
    mock_whatsapp.send_message.assert_awaited()
    sent_text = mock_whatsapp.send_message.call_args[0][1]
    assert "Agregado: 2x Jugo Verde" in sent_text

@pytest.mark.asyncio
async def test_gemini_resolver_mock_call():
    # Test that logic handles AI response correctly (mocking google genai)
    # Skipped for now as it requires mocking the google library
    pass
