"""La oferta de catálogo: cuándo se hace, cómo viaja por cada canal y cómo se acepta.

Lo que el `.feature` afirma es la conversación de punta a punta. Aquí quedan las piezas que no son
de negocio sino de canal y de estado: que Telegram la reciba con botón y WhatsApp sin él, que un
«de acuerdo» —que ninguna lista de palabras va a cubrir— la acepte porque el modelo lo clasifica
como `Confirmation`, y que aceptar no reabra nada.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.models import intent as intent_models
from app.domain.models import user as user_models
from app.domain.models.message import IncomingMessage, MessageChannel
from app.domain.models.product import Product
from app.domain.ports import services as service_ports
from app.use_cases.messages import MessageUseCases
from app.use_cases.messages.offer import OFFER_CALLBACK
from tests.mocks import (
    InMemoryMessageRepository,
    InMemoryRecommendationRepository,
    InMemoryUserRepository,
    MockEmbeddingService,
    MockWhatsAppService,
)

SENDER_ID = "52155500001"


class FixedIntentResolver(service_ports.IntentResolver):
    def __init__(self, intent: str = "Health", confidence: float = 0.9):
        self.intent = intent
        self.confidence = confidence

    async def resolve(self, text: str, context=None) -> intent_models.IntentResult:
        return intent_models.IntentResult(
            intent=self.intent, confidence=self.confidence, response_text=f"Respuesta a: {text}"
        )


class StubProductRepository:
    def __init__(self):
        self.product = Product(id=uuid.uuid4(), name="Té de tila a granel", price=45.0, category="Alimentación")

    async def search_semantic(self, *args, **kwargs) -> list[Product]:
        return [self.product]

    async def search_semantic_near(self, *args, **kwargs) -> list[Product]:
        return [self.product]


class Harness:
    def __init__(self, intent: str = "Sleep and rest", confidence: float = 0.9):
        self.messaging = MockWhatsAppService()
        self.user_repo = InMemoryUserRepository()
        self.message_repo = InMemoryMessageRepository()
        self.recommendation_repo = InMemoryRecommendationRepository()
        self.embedding_service = MockEmbeddingService()
        self.intent_resolver = FixedIntentResolver(intent, confidence)
        self.product_repo = StubProductRepository()
        self.use_cases = MessageUseCases(
            message_repo=self.message_repo,
            user_repo=self.user_repo,
            messaging_service=self.messaging,
            intent_resolver=self.intent_resolver,
            product_repo=self.product_repo,
            order_repo=None,
            embedding_service=self.embedding_service,
            recommendation_repo=self.recommendation_repo,
        )
        self._count = 0

    async def send(self, text: str, channel=MessageChannel.WHATSAPP, callback_data: str | None = None) -> None:
        self._count += 1
        await self.use_cases.handle(
            IncomingMessage(
                channel=channel,
                sender_id=SENDER_ID,
                sender_name="Persona de prueba",
                text=text,
                external_message_id=f"msg-{self._count}",
                callback_data=callback_data,
            )
        )

    async def open_offer(self, query: str = "no puedo dormir", age: timedelta = timedelta(minutes=5)):
        user = await self.user_repo.create(user_models.UserBase(external_id=SENDER_ID, name="Persona de prueba"))
        session = await self.recommendation_repo.create(
            user_id=user.id, intent="Sleep and rest", query=query, product_ids=[], accepted=False
        )
        session.created_at = datetime.now(UTC) - age
        return session

    @property
    def texts(self) -> list[str]:
        return [m["content"] for m in self.messaging.sent_messages] + [o["text"] for o in self.messaging.sent_options]


@pytest.mark.asyncio
async def test_telegram_recibe_la_oferta_con_boton():
    """En Telegram la oferta se contesta con un toque, igual que «ver más opciones»."""
    harness = Harness()

    await harness.send("no puedo dormir", channel=MessageChannel.TELEGRAM)

    assert len(harness.messaging.sent_options) == 1
    offer = harness.messaging.sent_options[0]
    assert [opt["id"] for opt in offer["options"]] == [OFFER_CALLBACK]
    assert harness.messaging.sent_products == []


@pytest.mark.asyncio
async def test_whatsapp_recibe_la_oferta_como_texto_con_instruccion():
    """Sin botones nativos, la única respuesta posible es escribir: hay que decirlo."""
    harness = Harness()

    await harness.send("no puedo dormir")

    assert harness.messaging.sent_options == []
    offer = harness.texts[-1]
    assert "productos o servicios" in offer
    assert "sí" in offer.lower()


@pytest.mark.asyncio
async def test_la_oferta_deja_una_sesion_pendiente_y_no_busca():
    """Ofrecer no es buscar: no se gasta un embedding hasta que alguien diga que sí."""
    harness = Harness()

    await harness.send("no puedo dormir")

    sessions = harness.recommendation_repo.sessions
    assert len(sessions) == 1
    assert sessions[0].accepted_at is None
    assert sessions[0].query == "no puedo dormir"
    assert sessions[0].product_ids == []
    assert harness.embedding_service.embedded_texts == []


@pytest.mark.asyncio
async def test_el_boton_de_telegram_busca_sin_repetir_el_consejo():
    harness = Harness()
    await harness.open_offer()

    await harness.send("[Botón pulsado]", channel=MessageChannel.TELEGRAM, callback_data=OFFER_CALLBACK)

    assert [p["product"].name for p in harness.messaging.sent_products] == [harness.product_repo.product.name]
    assert not any(texto.startswith("Respuesta a:") for texto in harness.texts), harness.texts


@pytest.mark.asyncio
async def test_una_confirmacion_que_ninguna_lista_cubre_tambien_acepta():
    """«De acuerdo» no está en la lista de síes, pero el modelo lo clasifica como `Confirmation`."""
    harness = Harness(intent="Confirmation", confidence=0.95)
    await harness.open_offer()

    await harness.send("de acuerdo")

    assert [p["product"].name for p in harness.messaging.sent_products] == [harness.product_repo.product.name]
    assert harness.recommendation_repo.sessions[0].accepted_at is not None


@pytest.mark.asyncio
async def test_aceptar_dos_veces_no_vuelve_a_buscar():
    """Una oferta se acepta una vez. El segundo sí ya no tiene a qué contestar."""
    harness = Harness()
    session = await harness.open_offer()

    await harness.send("sí")
    primera_aceptacion = session.accepted_at
    productos_tras_el_primer_si = len(harness.messaging.sent_products)

    harness.intent_resolver.intent = "Confirmation"
    await harness.send("sí")

    assert session.accepted_at == primera_aceptacion
    assert len(harness.messaging.sent_products) == productos_tras_el_primer_si
    assert len(harness.recommendation_repo.sessions) == 1


@pytest.mark.asyncio
async def test_pedir_mas_opciones_no_vuelve_a_ofrecer():
    """Quien pagina el catálogo ya lo pidió; volver a preguntarle es ruido."""
    harness = Harness()
    session = await harness.open_offer()
    session.accepted_at = datetime.now(UTC)
    session.product_ids = [str(uuid.uuid4())]

    await harness.send("dame más opciones")

    assert not any("productos o servicios cerca de ti" in texto for texto in harness.texts), harness.texts
    assert harness.messaging.sent_products != []
