"""Unit tests for MessageUseCases.handle()

Covers behaviour that isn't exercised by the broader BDD tests:
- Deduplication (duplicate external_message_id)
- Auto-creation of new user on first contact
- Low-confidence food-order fallback message
- Non-food-order intent (e.g. Sleep and rest) goes straight to AI response
- Outgoing message is always persisted
- messaging_service receives the reply
"""
import uuid
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from app.domain.models import user as user_models
from app.domain.models import intent as intent_models
from app.domain.models import message as message_models
from app.domain.models.message import IncomingMessage, MessageChannel, Message, MessageDirection, MessageType
from app.use_cases.messages import MessageUseCases


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_incoming(text="Hola", external_id="msg-001", sender_id="52155500001"):
    return IncomingMessage(
        channel=MessageChannel.WHATSAPP,
        sender_id=sender_id,
        sender_name="Test User",
        text=text,
        external_message_id=external_id,
    )


TEST_USER_ID = uuid.uuid4()
TEST_MSG_ID = uuid.uuid4()

def make_user(external_id="52155500001"):
    return user_models.User(id=TEST_USER_ID, external_id=external_id, name="Test User", created_at=datetime.now())


def make_saved_message(content="Hola"):
    return MagicMock(id=TEST_MSG_ID, content=content)


def build_use_case(
    message_repo=None, user_repo=None, messaging=None,
    intent_resolver=None, product_repo=None, order_repo=None,
    embedding_service=None
):
    return MessageUseCases(
        message_repo=message_repo or AsyncMock(),
        user_repo=user_repo or AsyncMock(),
        messaging_service=messaging or AsyncMock(),
        intent_resolver=intent_resolver or AsyncMock(),
        product_repo=product_repo or AsyncMock(),
        order_repo=order_repo or AsyncMock(),
        embedding_service=embedding_service or AsyncMock(),
    )


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_duplicate_message_is_ignored():
    """When external_message_id already exists, the handler exits early."""
    message_repo = AsyncMock()
    # Return an existing message — signals duplicate
    message_repo.get_by_external_message_id.return_value = make_saved_message()
    user_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(message_repo=message_repo, user_repo=user_repo, messaging=messaging)
    await uc.handle(make_incoming())

    user_repo.get_by_external_id.assert_not_awaited()
    messaging.send_message.assert_not_awaited()
    # Only one DB call was made (the dedup check)
    message_repo.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_new_user_is_created_on_first_contact():
    """If user doesn't exist yet, it must be created before processing."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message()
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = None   # user doesn't exist
    created_user = make_user()
    user_repo.create.return_value = created_user

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Greeting", confidence=1.0, response_text="¡Hola!"
    )
    product_repo = AsyncMock()
    product_repo.get_all.return_value = []
    order_repo = AsyncMock()
    order_repo.get_active_order.return_value = None
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo, user_repo=user_repo, messaging=messaging,
        intent_resolver=intent_resolver, product_repo=product_repo, order_repo=order_repo
    )
    await uc.handle(make_incoming())

    user_repo.create.assert_awaited_once()
    created = user_repo.create.call_args[0][0]
    assert created.external_id == "52155500001"
    assert created.name == "Test User"


@pytest.mark.asyncio
async def test_low_confidence_food_intent_sends_clarification():
    """confidence < 0.7 on Order food → clarification message, not order handling."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("quiero algo")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Order food", confidence=0.5, response_text="Algo rico"
    )
    product_repo = AsyncMock()
    product_repo.get_all.return_value = []
    order_repo = AsyncMock()
    order_repo.get_active_order.return_value = None
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo, user_repo=user_repo, messaging=messaging,
        intent_resolver=intent_resolver, product_repo=product_repo, order_repo=order_repo
    )
    await uc.handle(make_incoming(text="quiero algo"))

    order_repo.create.assert_not_awaited()   # no order created
    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "específico" in sent_text


@pytest.mark.asyncio
async def test_non_food_intent_sends_ai_response_directly():
    """For any intent other than Order food, the AI response is sent as-is."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("¿cómo duermo mejor?")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Sleep and rest", confidence=0.95, response_text="Duerme 8 horas."
    )
    product_repo = AsyncMock()
    product_repo.get_all.return_value = []
    order_repo = AsyncMock()
    order_repo.get_active_order.return_value = None
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo, user_repo=user_repo, messaging=messaging,
        intent_resolver=intent_resolver, product_repo=product_repo, order_repo=order_repo
    )
    await uc.handle(make_incoming(text="¿cómo duermo mejor?"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "Duerme 8 horas." in sent_text


@pytest.mark.asyncio
async def test_outgoing_message_always_persisted():
    """The bot's reply must always be saved to DB, regardless of intent."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message()
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Greeting", confidence=1.0, response_text="¡Hola!"
    )
    product_repo = AsyncMock()
    product_repo.get_all.return_value = []
    order_repo = AsyncMock()
    order_repo.get_active_order.return_value = None

    uc = build_use_case(
        message_repo=message_repo, user_repo=user_repo,
        intent_resolver=intent_resolver, product_repo=product_repo, order_repo=order_repo
    )
    await uc.handle(make_incoming())

    # create() called twice: once for incoming, once for outgoing
    assert message_repo.create.await_count == 2
    outgoing_call = message_repo.create.await_args_list[1][0][0]
    assert outgoing_call.direction == MessageDirection.OUTGOING
    assert outgoing_call.content == "¡Hola!"


@pytest.mark.asyncio
async def test_missing_ai_response_text_uses_fallback():
    """If AI returns no response_text, a fallback message is sent."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message()
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="unknown", confidence=0.1, response_text=None  # no text
    )
    product_repo = AsyncMock()
    product_repo.get_all.return_value = []
    order_repo = AsyncMock()
    order_repo.get_active_order.return_value = None
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo, user_repo=user_repo, messaging=messaging,
        intent_resolver=intent_resolver, product_repo=product_repo, order_repo=order_repo
    )
    await uc.handle(make_incoming())

    sent_text = messaging.send_message.call_args[0][1]
    assert "No entendí" in sent_text
