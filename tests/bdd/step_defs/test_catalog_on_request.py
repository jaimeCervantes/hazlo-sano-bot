"""Escenarios de `features/catalog_on_request.feature` (slice 1).

Se conduce el orquestador con dobles en memoria en vez de la API: lo que estos escenarios afirman es
de conversación —qué mensajes salen y cuáles no—, y montar HTTP alrededor no lo haría más cierto.

Los pasos son síncronos y entran al orquestador con `asyncio.run`, como `test_dynamic_prompts.py`:
pytest-bdd 8.1 no espera corrutinas en los pasos, y un paso `async def` se quedaría sin ejecutar
fingiendo que pasó.

Los escenarios `@future` no se registran: pytest-bdd solo ata los que decora `@scenario`.
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from app.domain.models import intent as intent_models
from app.domain.models import user as user_models
from app.domain.models.message import IncomingMessage, MessageChannel
from app.domain.models.product import Product
from app.domain.ports import services as service_ports
from app.use_cases.messages import MessageUseCases
from tests.mocks import (
    InMemoryMessageRepository,
    InMemoryRecommendationRepository,
    InMemoryUserRepository,
    MockEmbeddingService,
    MockWhatsAppService,
)

FEATURE = "../../../features/catalog_on_request.feature"

SENDER_ID = "52155500001"

# El cierre con el que el consejo ofrece el catálogo, en vez de volcarlo. Es parte del propio
# mensaje de consejo (`compose_advice_message`), no un mensaje aparte.
OFFER_MARKER = "productos o servicios cerca de ti"


class ScriptedIntentResolver(service_ports.IntentResolver):
    """Devuelve la intención que el escenario haya fijado.

    Por omisión contesta `Health`: una intención real del prompt que **no** es de pilar ni de
    producto. Así, cuando un escenario acepta la oferta escribiendo «dale», lo único que puede haber
    reconocido ese sí es la lista de afirmaciones, y no una clasificación amable del modelo.
    """

    def __init__(self):
        self.intent = "Health"
        self.confidence = 0.9
        self.entities: dict = {}

    async def resolve(self, text: str, context=None) -> intent_models.IntentResult:
        return intent_models.IntentResult(
            intent=self.intent,
            confidence=self.confidence,
            entities=dict(self.entities),
            response_text=f"Respuesta a: {text}",
        )


class StubProductRepository:
    """Solo lo que el buscador usa. El catálogo siempre tiene algo que ofrecer."""

    def __init__(self):
        self.product = Product(
            id=uuid.uuid4(),
            name="Infusión de tila a granel",
            price=45.0,
            description="De productora local.",
            category="Alimentación",
        )

    async def search_semantic(self, *args, **kwargs) -> list[Product]:
        return [self.product]

    async def search_semantic_near(self, *args, **kwargs) -> list[Product]:
        return [self.product]


@pytest.fixture
def world():
    messaging = MockWhatsAppService()
    user_repo = InMemoryUserRepository()
    message_repo = InMemoryMessageRepository()
    recommendation_repo = InMemoryRecommendationRepository()
    embedding_service = MockEmbeddingService()
    intent_resolver = ScriptedIntentResolver()
    product_repo = StubProductRepository()

    use_cases = MessageUseCases(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging_service=messaging,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=None,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
    )

    return {
        "messaging": messaging,
        "user_repo": user_repo,
        "message_repo": message_repo,
        "recommendation_repo": recommendation_repo,
        "embedding_service": embedding_service,
        "intent_resolver": intent_resolver,
        "product_repo": product_repo,
        "use_cases": use_cases,
        "text": "",
        "message_count": 0,
    }


def _handle(world, text: str) -> None:
    world["message_count"] += 1
    asyncio.run(
        world["use_cases"].handle(
            IncomingMessage(
                channel=MessageChannel.WHATSAPP,
                sender_id=SENDER_ID,
                sender_name="Persona de prueba",
                text=text,
                external_message_id=f"msg-{world['message_count']}",
            )
        )
    )


def _open_offer(world, query: str, age: timedelta) -> None:
    """Deja una oferta hecha y sin contestar, envejecida a mano."""

    async def _run():
        user = await world["user_repo"].create(user_models.UserBase(external_id=SENDER_ID, name="Persona de prueba"))
        session = await world["recommendation_repo"].create(
            user_id=user.id, intent="Sleep and rest", query=query, product_ids=[], accepted=False
        )
        session.created_at = datetime.now(UTC) - age

    asyncio.run(_run())


# ── Given ─────────────────────────────────────────────────────────────────────


@given(parsers.parse('una persona escribe "{text}"'))
def persona_escribe(world, text):
    world["text"] = text


@given(parsers.parse('el bot reconoce la intención "{intent}" con confianza {confidence:f}'))
def bot_reconoce_intencion(world, intent, confidence):
    world["intent_resolver"].intent = intent
    world["intent_resolver"].confidence = confidence


@given(parsers.parse('el modelo propone buscar "{terminos}"'))
def modelo_propone_terminos(world, terminos):
    world["intent_resolver"].entities = {"search_terms": terminos}


@given(parsers.parse('el bot ofreció buscar productos hace {minutes:d} minutos para la consulta "{query}"'))
def oferta_de_hace_minutos(world, minutes, query):
    _open_offer(world, query, timedelta(minutes=minutes))


@given(parsers.parse('el bot ofreció buscar productos hace {hours:d} horas para la consulta "{query}"'))
def oferta_de_hace_horas(world, hours, query):
    _open_offer(world, query, timedelta(hours=hours))


# ── When ──────────────────────────────────────────────────────────────────────


@when("el bot atiende el mensaje")
def bot_atiende(world):
    _handle(world, world["text"])


@when(parsers.parse('la persona responde "{text}"'))
def persona_responde(world, text):
    _handle(world, text)


# ── Then ──────────────────────────────────────────────────────────────────────


def _all_texts(world) -> list[str]:
    return [m["content"] for m in world["messaging"].sent_messages] + [
        o["text"] for o in world["messaging"].sent_options
    ]


@then("el bot ofrece buscar productos y servicios relacionados")
def ofrece_buscar(world):
    assert any(OFFER_MARKER in text for text in _all_texts(world)), _all_texts(world)


@then("el bot no ofrece buscar productos")
def no_ofrece_buscar(world):
    assert not any(OFFER_MARKER in text for text in _all_texts(world)), _all_texts(world)


@then("el bot no envía ningún producto")
def no_envia_productos(world):
    assert world["messaging"].sent_products == []


@then("el bot envía los productos encontrados")
def envia_productos(world):
    assert [p["product"].name for p in world["messaging"].sent_products] == [world["product_repo"].product.name]


@then(parsers.parse('el bot busca productos para la consulta "{query}"'))
def busca_con_la_consulta_original(world, query):
    embedded = world["embedding_service"].embedded_texts
    assert any(query in text for text in embedded), embedded


@then(parsers.parse('el bot no busca productos para la consulta "{query}"'))
def no_busca_con_esa_consulta(world, query):
    embedded = world["embedding_service"].embedded_texts
    assert not any(query in text for text in embedded), embedded


@then("la oferta queda marcada como aceptada")
def oferta_aceptada(world):
    sessions = world["recommendation_repo"].sessions
    assert len(sessions) == 1, "aceptar una oferta la completa, no abre otra"
    assert sessions[0].accepted_at is not None


# ── Escenarios del slice 1 ────────────────────────────────────────────────────


@scenario(FEATURE, "Con una consulta de pilar, el bot ofrece buscar en vez de mandar productos")
def test_pilar_ofrece_en_vez_de_mandar():
    pass


@scenario(FEATURE, "Aceptar la oferta dispara la búsqueda con la consulta original")
def test_aceptar_dispara_la_busqueda():
    pass


@scenario(FEATURE, "Ignorar la oferta no manda productos")
def test_ignorar_la_oferta():
    pass


@scenario(FEATURE, "Una oferta de ayer no la revive un sí de hoy")
def test_oferta_caducada():
    pass


@scenario(FEATURE, "Quien pide un producto no tiene que pedirlo dos veces")
def test_pedido_explicito_no_pregunta():
    pass


# ── Escenarios del slice 1b ───────────────────────────────────────────────────


@scenario(FEATURE, "Se busca con los términos concretos que propuso el modelo")
def test_busca_con_los_terminos_del_modelo():
    pass


@scenario(FEATURE, "Sin términos del modelo se busca con el mensaje, como siempre")
def test_sin_terminos_busca_con_el_mensaje():
    pass


@scenario(FEATURE, "Quien pide un producto también se beneficia de los términos")
def test_pedido_explicito_usa_los_terminos():
    pass
