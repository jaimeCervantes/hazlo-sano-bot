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
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.domain.models import intent as intent_models
from app.domain.models import user as user_models
from app.domain.models.message import IncomingMessage, MessageChannel, MessageDirection
from app.domain.models.practice import Practice
from app.use_cases.messages import MessageUseCases

# ── Helpers ───────────────────────────────────────────────────────────────────


def make_incoming(
    text="Hola",
    external_id="msg-001",
    sender_id="52155500001",
    channel=MessageChannel.WHATSAPP,
    callback_data=None,
):
    return IncomingMessage(
        channel=channel,
        sender_id=sender_id,
        sender_name="Test User",
        text=text,
        external_message_id=external_id,
        callback_data=callback_data,
    )


TEST_USER_ID = str(uuid.uuid4())
TEST_MSG_ID = uuid.uuid4()


def make_user(external_id="52155500001"):
    return user_models.User(id=TEST_USER_ID, external_id=external_id, name="Test User", created_at=datetime.now())


def make_saved_message(content="Hola"):
    return MagicMock(id=TEST_MSG_ID, content=content)


def build_use_case(
    message_repo=None,
    user_repo=None,
    messaging=None,
    intent_resolver=None,
    product_repo=None,
    order_repo=None,
    embedding_service=None,
    recommendation_repo=None,
    practice_repo=None,
):
    # Only set default if not provided
    if recommendation_repo is None:
        recommendation_repo = AsyncMock()
        recommendation_repo.get_last_by_user.return_value = None

    return MessageUseCases(
        message_repo=message_repo or AsyncMock(),
        user_repo=user_repo or AsyncMock(),
        messaging_service=messaging or AsyncMock(),
        intent_resolver=intent_resolver or AsyncMock(),
        product_repo=product_repo or AsyncMock(),
        order_repo=order_repo or AsyncMock(),
        embedding_service=embedding_service or AsyncMock(),
        recommendation_repo=recommendation_repo,
        practice_repo=practice_repo,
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
    user_repo.get_by_external_id.return_value = None  # user doesn't exist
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
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo,
    )
    await uc.handle(make_incoming())

    user_repo.create.assert_awaited_once()
    created = user_repo.create.call_args[0][0]
    assert created.external_id == "52155500001"
    assert created.name == "Test User"


@pytest.mark.asyncio
async def test_low_confidence_food_intent_sends_clarification():
    """confidence < 0.7 on Find product or service → clarification message."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("quiero algo")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Find product or service", confidence=0.5, response_text="Pechuga de pollo asada"
    )
    product_repo = AsyncMock()
    product_repo.get_all.return_value = []
    order_repo = AsyncMock()
    order_repo.get_active_order.return_value = None
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo,
    )
    await uc.handle(make_incoming(text="quiero algo"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "Pechuga de pollo asada" in sent_text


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
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo,
    )
    await uc.handle(make_incoming(text="¿cómo duermo mejor?"))

    messaging.send_message.assert_awaited()
    sent_text = messaging.send_message.call_args_list[0][0][1]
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
        message_repo=message_repo,
        user_repo=user_repo,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo,
    )
    await uc.handle(make_incoming())

    # create() called twice: once for incoming, once for outgoing
    assert message_repo.create.await_count == 2
    outgoing_call = message_repo.create.await_args_list[1][0][0]
    assert outgoing_call.direction == MessageDirection.OUTGOING
    assert outgoing_call.content == "¡Hola!"


@pytest.mark.asyncio
async def test_location_message_updates_user_and_sends_confirmation():
    """When the user shares a location, update_location is called."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("📍 Ubicación compartida")

    user_repo = AsyncMock()
    existing_user = make_user()
    user_repo.get_by_external_id.return_value = existing_user
    user_repo.update_location.return_value = existing_user

    intent_resolver = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
    )

    location_msg = IncomingMessage(
        channel=MessageChannel.TELEGRAM,
        sender_id="52155500001",
        sender_name="Test User",
        text="📍 Ubicación compartida",
        external_message_id="loc-001",
        latitude=19.4326,
        longitude=-99.1332,
    )
    await uc.handle(location_msg)

    user_repo.update_location.assert_awaited_once_with(existing_user.id, 19.4326, -99.1332)
    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "Ubicación recibida" in sent_text
    intent_resolver.resolve.assert_not_awaited()


@pytest.mark.asyncio
async def test_product_search_uses_location_when_available():
    """When user has last_latitude and last_longitude, search_semantic_near is used."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("quiero jugo verde")
    # Need > 1 messages so it triggers search
    message_repo.get_last_messages.return_value = [
        MagicMock(direction=MessageDirection.INCOMING),
        MagicMock(direction=MessageDirection.INCOMING),
    ]

    user_with_location = make_user()
    user_with_location.last_latitude = 19.4326
    user_with_location.last_longitude = -99.1332

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = user_with_location

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Find product or service", confidence=0.9, response_text="¡Claro!"
    )

    product_repo = AsyncMock()
    product_repo.search_semantic_near.return_value = []
    product_repo.search_semantic.return_value = []

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = None

    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="quiero jugo verde"))

    product_repo.search_semantic_near.assert_awaited_once()


@pytest.mark.asyncio
async def test_reuse_recommendation_session_on_more_request():
    """If user asks for 'más', it should reuse the previous session and exclude seen IDs."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.get_last_messages.return_value = [
        MagicMock(direction=MessageDirection.INCOMING),
        MagicMock(direction=MessageDirection.INCOMING),
    ]

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="suggest", confidence=1.0, response_text="Aquí tienes más."
    )

    old_product_id = uuid.uuid4()
    recommendation_repo = AsyncMock()
    last_rec = MagicMock()
    last_rec.intent = "Find product or service"
    last_rec.query = "jugos"
    last_rec.product_ids = [str(old_product_id)]
    last_rec.created_at = datetime.now(UTC)
    recommendation_repo.get_last_by_user.return_value = last_rec

    product_repo = AsyncMock()
    product_repo.search_semantic.return_value = []

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        recommendation_repo=recommendation_repo,
        embedding_service=embedding_service,
    )

    await uc.handle(make_incoming(text="dame más"))

    # Verify recommendation_repo was queried
    recommendation_repo.get_last_by_user.assert_awaited_once()
    # Verify product_repo.search_semantic was called with exclude_ids
    product_repo.search_semantic.assert_awaited_once()
    call_kwargs = product_repo.search_semantic.call_args.kwargs
    assert old_product_id in call_kwargs["exclude_ids"]


# ── Producto vs consejo (docs/features/product-vs-advice-intent.md) ──────────


@pytest.mark.asyncio
async def test_product_intent_skips_advice_and_sends_products_only():
    """Un pedido explícito de producto no antepone consejo ni práctica: solo productos."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("quiero miel")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Find product or service", confidence=0.9, response_text="Aquí tienes miel."
    )

    fake_product = MagicMock(id=uuid.uuid4(), name="Miel de abeja")
    product_repo = AsyncMock()
    product_repo.search_semantic.return_value = [fake_product]

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    practice_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        practice_repo=practice_repo,
    )

    await uc.handle(make_incoming(text="quiero miel"))

    messaging.send_product_message.assert_awaited_once_with("52155500001", fake_product)
    messaging.send_message.assert_not_awaited()
    practice_repo.pillar_for_intent.assert_not_awaited()


@pytest.mark.asyncio
async def test_product_intent_without_matches_sends_fallback_without_advice():
    """Sin coincidencias, va el mensaje de 'no encontrado', nunca el consejo del LLM."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("quiero algo raro")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Find product or service", confidence=0.9, response_text="Aquí tienes opciones."
    )

    product_repo = AsyncMock()
    product_repo.search_semantic.return_value = []

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
    )

    await uc.handle(make_incoming(text="quiero algo raro"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "Aquí tienes opciones." not in sent_text
    assert "no encontré" in sent_text.lower()

    # El fallback se envía por Telegram/WhatsApp, pero también debe quedar en el historial —
    # antes se mandaba sin pasar por message_repo y el hueco solo se veía comparando contra la
    # base en producción.
    assert message_repo.create.await_count == 2
    outgoing_call = message_repo.create.await_args_list[1][0][0]
    assert outgoing_call.direction == MessageDirection.OUTGOING
    assert "no encontré" in outgoing_call.content.lower()


@pytest.mark.asyncio
async def test_pillar_intent_combines_advice_and_practice_in_one_message_and_skips_search():
    """Un pedido de consejo de pilar junta consejo + estudio en un solo mensaje y no busca productos."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("no puedo dormir")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Sleep and rest", confidence=0.95, response_text="Duerme 8 horas."
    )

    practice = Practice(
        id=uuid.uuid4(),
        key="sleep-mental-unload",
        pillar_key="sleep",
        title="La descarga mental",
        summary="Escribir cinco minutos lo pendiente antes de dormir.",
    )
    practice_repo = AsyncMock()
    practice_repo.pillar_for_intent.return_value = "sleep"
    practice_repo.recommend.return_value = [practice]

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    product_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        practice_repo=practice_repo,
    )

    await uc.handle(make_incoming(text="no puedo dormir"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "Duerme 8 horas." in sent_text
    assert "La descarga mental" in sent_text
    assert "productos o servicios cerca" in sent_text.lower()

    product_repo.search_semantic.assert_not_awaited()
    product_repo.search_semantic_near.assert_not_awaited()
    messaging.send_product_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_pillar_intent_without_practice_still_asks_and_skips_search():
    """Sin práctica bajo el umbral, el consejo va solo pero con la misma pregunta de cierre."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("no puedo dormir")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Sleep and rest", confidence=0.95, response_text="Duerme 8 horas."
    )

    practice_repo = AsyncMock()
    practice_repo.pillar_for_intent.return_value = "sleep"
    practice_repo.recommend.return_value = []

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    product_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        practice_repo=practice_repo,
    )

    await uc.handle(make_incoming(text="no puedo dormir"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "Duerme 8 horas." in sent_text
    assert "productos o servicios cerca" in sent_text.lower()

    product_repo.search_semantic.assert_not_awaited()
    messaging.send_product_message.assert_not_awaited()


# ── Confirmación tras consejo pendiente (slice 2) ────────────────────────────


def _pending_advice_offer(intent="Sleep and rest", query="no puedo dormir", product_ids=None, age=None, accepted=False):
    offer = MagicMock()
    offer.id = uuid.uuid4()
    offer.intent = intent
    offer.query = query
    offer.product_ids = product_ids if product_ids is not None else []
    offer.created_at = datetime.now(UTC) - age if age else datetime.now(UTC)
    # Hay que fijarlo a mano: un MagicMock inventa cualquier atributo que se le pida, así que sin
    # esta línea `accepted_at` sería un Mock —no None— y ninguna oferta parecería pendiente.
    offer.accepted_at = datetime.now(UTC) if accepted else None
    return offer


@pytest.mark.asyncio
async def test_confirmation_after_pending_advice_triggers_product_search():
    """Un 'sí' tras el consejo busca con el pilar/consulta guardados, no con el texto 'sí'."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("sí")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Confirmation", confidence=0.95, response_text="✅ ¡Perfecto!"
    )

    pending_offer = _pending_advice_offer()
    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = pending_offer

    fake_product = MagicMock(id=uuid.uuid4(), name="Té de manzanilla")
    product_repo = AsyncMock()
    product_repo.search_semantic.return_value = [fake_product]

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="sí"))

    embedding_service.generate_embedding.assert_awaited_once_with("no puedo dormir. Sleep and rest")
    messaging.send_product_message.assert_awaited_once_with("52155500001", fake_product)
    recommendation_repo.add_product_ids.assert_awaited_once()
    assert recommendation_repo.add_product_ids.call_args[0][0] == pending_offer.id
    messaging.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirmation_after_pending_advice_without_matches_sends_fallback():
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("claro")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Confirmation", confidence=0.9, response_text="✅ ¡Perfecto!"
    )

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = _pending_advice_offer()

    product_repo = AsyncMock()
    product_repo.search_semantic.return_value = []

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="claro"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "no encontré" in sent_text.lower()
    assert "¡Perfecto!" not in sent_text


@pytest.mark.asyncio
async def test_confirmation_without_pending_offer_sends_response_text():
    """Sin oferta previa (o ya consumida), Confirmation se comporta como antes: solo el texto del LLM."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("sí")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Confirmation", confidence=0.9, response_text="✅ ¡Perfecto! Continuemos."
    )

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = None

    product_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="sí"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "¡Perfecto! Continuemos." in sent_text
    product_repo.search_semantic.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirmation_with_already_consumed_offer_sends_response_text():
    """Una recomendación que ya tiene productos no es una oferta pendiente: no se re-busca sola."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("sí")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Confirmation", confidence=0.9, response_text="✅ ¡Perfecto!"
    )

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = _pending_advice_offer(
        accepted=True, product_ids=[str(uuid.uuid4())]
    )

    product_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="sí"))

    messaging.send_message.assert_awaited_once()
    product_repo.search_semantic.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirmation_with_stale_offer_sends_response_text():
    """Una oferta de hace más de una hora ya no cuenta como pendiente."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("sí")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Confirmation", confidence=0.9, response_text="✅ ¡Perfecto!"
    )

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = _pending_advice_offer(age=timedelta(hours=2))

    product_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="sí"))

    messaging.send_message.assert_awaited_once()
    product_repo.search_semantic.assert_not_awaited()


@pytest.mark.asyncio
async def test_pillar_advice_message_persists_a_pending_offer_for_confirmation():
    """El turno de consejo deja una marca vacía para que un 'sí' posterior sepa qué buscar."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("no puedo dormir")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Sleep and rest", confidence=0.95, response_text="Duerme 8 horas."
    )

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = None

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        intent_resolver=intent_resolver,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="no puedo dormir"))

    recommendation_repo.create.assert_awaited_once()
    kwargs = recommendation_repo.create.call_args.kwargs
    assert kwargs["intent"] == "Sleep and rest"
    assert kwargs["query"] == "no puedo dormir"
    assert kwargs["product_ids"] == []


# ── seeks_product: señal aparte del intent (2026-09-18) ──────────────────────


@pytest.mark.asyncio
async def test_seeks_product_true_on_a_pillar_intent_still_skips_advice():
    """«Quiero comer algo con huevos» cae en el pilar de alimentación, pero pide catálogo."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("Quiero comer algo con huevos, tienes algo?")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Natural and nutritious food",
        confidence=0.98,
        seeks_product=True,
        response_text="¡Claro! Buscando huevo cerca de ti.",
    )

    fake_product = MagicMock(id=uuid.uuid4(), name="Omelet con ensalada")
    product_repo = AsyncMock()
    product_repo.search_semantic.return_value = [fake_product]

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    practice_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        practice_repo=practice_repo,
    )

    await uc.handle(make_incoming(text="Quiero comer algo con huevos, tienes algo?"))

    messaging.send_product_message.assert_awaited_once_with("52155500001", fake_product)
    messaging.send_message.assert_not_awaited()
    practice_repo.pillar_for_intent.assert_not_awaited()


@pytest.mark.asyncio
async def test_seeks_product_false_on_a_pillar_intent_still_gives_advice():
    """Sin la señal, un pilar sin item nombrado sigue yendo por consejo (comportamiento previo)."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("algo para comer")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Natural and nutritious food",
        confidence=0.98,
        seeks_product=False,
        response_text="Busca alimentos reales, sin etiquetas complicadas.",
    )

    product_repo = AsyncMock()
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
    )

    await uc.handle(make_incoming(text="algo para comer"))

    messaging.send_message.assert_awaited_once()
    sent_text = messaging.send_message.call_args[0][1]
    assert "Busca alimentos reales" in sent_text
    messaging.send_product_message.assert_not_awaited()


# ── Botón de confirmación en Telegram (2026-09-18) ────────────────────────────


@pytest.mark.asyncio
async def test_advice_message_sends_confirmation_button_only_on_telegram():
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("no puedo dormir")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Sleep and rest", confidence=0.95, response_text="Duerme 8 horas."
    )

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = None
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="no puedo dormir", channel=MessageChannel.TELEGRAM))

    messaging.send_options_message.assert_awaited_once()
    call_args = messaging.send_options_message.call_args
    assert call_args.kwargs["options"] == [{"title": "✅ Sí, buscar", "id": "confirm_advice_search"}]


@pytest.mark.asyncio
async def test_advice_message_skips_confirmation_button_on_whatsapp():
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("no puedo dormir")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()
    intent_resolver.resolve.return_value = intent_models.IntentResult(
        intent="Sleep and rest", confidence=0.95, response_text="Duerme 8 horas."
    )

    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = None
    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(make_incoming(text="no puedo dormir", channel=MessageChannel.WHATSAPP))

    messaging.send_options_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirm_button_bypasses_llm_and_searches_pending_offer():
    """El botón resuelve el intent sin llamar a Gemini, igual que el de 'más opciones'."""
    message_repo = AsyncMock()
    message_repo.get_by_external_message_id.return_value = None
    message_repo.create.return_value = make_saved_message("[Botón pulsado]")
    message_repo.get_last_messages.return_value = []

    user_repo = AsyncMock()
    user_repo.get_by_external_id.return_value = make_user()

    intent_resolver = AsyncMock()

    pending_offer = _pending_advice_offer(intent="Sleep and rest", query="no puedo dormir")
    recommendation_repo = AsyncMock()
    recommendation_repo.get_last_by_user.return_value = pending_offer

    fake_product = MagicMock(id=uuid.uuid4(), name="Té de manzanilla")
    product_repo = AsyncMock()
    product_repo.search_semantic.return_value = [fake_product]

    embedding_service = AsyncMock()
    embedding_service.generate_embedding.return_value = [0.1] * 768

    messaging = AsyncMock()

    uc = build_use_case(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
    )

    await uc.handle(
        make_incoming(text="[Botón pulsado]", channel=MessageChannel.TELEGRAM, callback_data="confirm_advice_search")
    )

    intent_resolver.resolve.assert_not_awaited()
    messaging.send_product_message.assert_awaited_once_with("52155500001", fake_product)
