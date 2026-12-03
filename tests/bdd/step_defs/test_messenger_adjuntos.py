"""Escenarios de `features/messenger_adjuntos.feature`.

El primero entra por el webhook de verdad (lo que se prueba es qué le llega al caso de uso desde un
aviso de Facebook); los demás conducen el orquestador con dobles en memoria, como
`test_catalog_on_request.py`. Los pasos son síncronos y entran con `asyncio.run`: pytest-bdd 8.1 no
espera corrutinas en los pasos.
"""

import asyncio
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenario, then, when

from app.api import dependencies
from app.domain.models import intent as intent_models
from app.domain.models.message import IncomingMessage, MessageChannel
from app.domain.models.product import Product
from app.domain.ports import services as service_ports
from app.domain.ports.services import EmbeddingUnavailableError
from app.use_cases.messages import MessageUseCases
from app.use_cases.messages.search import ProductSearcher
from tests.mocks import (
    InMemoryMessageRepository,
    InMemoryRecommendationRepository,
    InMemoryUserRepository,
    MockEmbeddingService,
    MockWhatsAppService,
)

FEATURE = "../../../features/messenger_adjuntos.feature"

SENDER_ID = "28959608607015548"
IMAGE_URL = "https://scontent.xx.fbcdn.net/v/t1.15752-9/pan-de-muerto.jpg"


# ── Escenario 1: el webhook ─────────────────────────────────────────────────────────────────────


class RecordingUseCases:
    def __init__(self):
        self.handled: list[IncomingMessage] = []

    async def handle(self, msg: IncomingMessage) -> None:
        self.handled.append(msg)


@scenario(FEATURE, "Un aviso de Facebook con varios mensajes los entrega todos")
def test_un_aviso_con_varios_mensajes():
    pass


@pytest.fixture
def webhook(client: TestClient):
    recorder = RecordingUseCases()
    client.app.dependency_overrides[dependencies.get_facebook_message_use_cases] = lambda: recorder
    return {"client": client, "recorder": recorder, "payload": None}


@given(parsers.parse('un aviso de Messenger con una imagen y el texto "{text}"'))
def aviso_con_imagen_y_texto(webhook, text: str):
    def event(mid: str, message: dict) -> dict:
        return {
            "sender": {"id": SENDER_ID},
            "recipient": {"id": "PAGE_ID"},
            "timestamp": 1761755659000,
            "message": {"mid": mid, **message},
        }

    webhook["payload"] = {
        "object": "page",
        "entry": [
            {
                "id": "PAGE_ID",
                "time": 1761755659000,
                "messaging": [
                    event("m_imagen", {"attachments": [{"type": "image", "payload": {"url": IMAGE_URL}}]}),
                    event("m_texto", {"text": text}),
                ],
            }
        ],
    }


@when("llega al webhook de Facebook")
def llega_al_webhook(webhook):
    webhook["response"] = webhook["client"].post("/api/v1/facebook/webhook", json=webhook["payload"])


@then(parsers.parse("el bot recibe {count:d} mensajes en el mismo orden"))
def recibe_mensajes_en_orden(webhook, count: int):
    assert webhook["response"].status_code == 200
    handled = webhook["recorder"].handled
    assert [m.external_message_id for m in handled] == ["m_imagen", "m_texto"][:count]
    assert len(handled) == count


@then("el primero trae la imagen y no trae texto")
def primero_trae_imagen(webhook):
    first = webhook["recorder"].handled[0]
    assert first.image_refs == [IMAGE_URL]
    assert first.text == ""


# ── Escenarios 2 y 3: el orquestador ────────────────────────────────────────────────────────────


class ScriptedIntentResolver(service_ports.IntentResolver):
    def __init__(self):
        self.intent = "Find product or service"
        self.entities: dict = {"search_terms": "pan de muerto"}
        self.response_text = "Aquí tienes."
        self.contexts: list[dict] = []

    async def resolve(self, text: str, context=None) -> intent_models.IntentResult:
        self.contexts.append(context or {})
        return intent_models.IntentResult(
            intent=self.intent,
            confidence=0.95,
            entities=dict(self.entities),
            response_text=self.response_text,
            seeks_product=True,
        )


class CatalogRepository:
    """Lo que el buscador usa del repositorio: semántica y texto literal."""

    def __init__(self, products: list[Product]):
        self.products = products
        self.semantic_calls = 0

    async def search_semantic(self, *args, **kwargs) -> list[Product]:
        self.semantic_calls += 1
        return self.products[:3]

    async def search_semantic_near(self, *args, **kwargs) -> list[Product]:
        self.semantic_calls += 1
        return self.products[:3]

    async def search_by_text(self, query: str, limit: int = 20) -> list[Product]:
        q = query.lower()
        return [p for p in self.products if q in p.name.lower() or q in (p.description or "").lower()][:limit]


def _product(name: str, description: str = "") -> Product:
    return Product(id=uuid.uuid4(), name=name, price=50.0, description=description, category="Alimentación")


@pytest.fixture
def world():
    messaging = MockWhatsAppService()
    resolver = ScriptedIntentResolver()
    catalog = CatalogRepository([_product("Pan de muerto de masa madre")])
    use_cases = MessageUseCases(
        message_repo=InMemoryMessageRepository(),
        user_repo=InMemoryUserRepository(),
        messaging_service=messaging,
        intent_resolver=resolver,
        product_repo=catalog,
        order_repo=None,
        embedding_service=MockEmbeddingService(),
        recommendation_repo=InMemoryRecommendationRepository(),
    )
    return {"messaging": messaging, "resolver": resolver, "catalog": catalog, "use_cases": use_cases, "n": 0}


def _handle(world, text: str, image_refs: list[str] | None = None) -> None:
    world["n"] += 1
    asyncio.run(
        world["use_cases"].handle(
            IncomingMessage(
                channel=MessageChannel.MESSENGER,
                sender_id=SENDER_ID,
                sender_name="Facebook User",
                text=text,
                external_message_id=f"m-{world['n']}",
                image_refs=image_refs or [],
            )
        )
    )


@scenario(FEATURE, "La imagen llega al modelo")
def test_la_imagen_llega_al_modelo():
    pass


@scenario(FEATURE, "Preguntar por disponibilidad sin decir qué producto")
def test_preguntar_sin_producto():
    pass


@given("una persona en Messenger")
def persona_en_messenger(world):
    pass


@given(parsers.parse('el modelo no sabe qué producto pide y propone preguntar "{question}"'))
def modelo_no_sabe(world, question: str):
    world["resolver"].entities = {"search_terms": [], "needs_product_name": True}
    world["resolver"].response_text = question


@when("manda solo una imagen de una publicación")
def manda_solo_imagen(world):
    _handle(world, "", image_refs=[IMAGE_URL])


@when(parsers.parse('escribe "{text}"'))
def escribe(world, text: str):
    _handle(world, text)


@then("el modelo recibe la imagen junto con el mensaje")
def modelo_recibe_imagen(world):
    assert world["resolver"].contexts[-1].get("image_refs") == [IMAGE_URL]


@then(parsers.parse('el bot contesta "{text}"'))
def bot_contesta(world, text: str):
    assert [m["content"] for m in world["messaging"].sent_messages] == [text]


@then("no envía productos")
def no_envia_productos(world):
    assert world["messaging"].sent_products == []
    assert world["catalog"].semantic_calls == 0


# ── Escenario 4: sin embeddings ────────────────────────────────────────────────────────────────


class FailingEmbeddingService(service_ports.EmbeddingService):
    async def generate_embedding(self, text: str) -> list[float]:
        raise EmbeddingUnavailableError("402 RESOURCE_EXHAUSTED")


@scenario(FEATURE, "Sin Gemini, la búsqueda sigue encontrando por palabras")
def test_sin_gemini_busca_por_palabras():
    pass


@pytest.fixture
def search_world():
    return {"products": [], "embedding": MockEmbeddingService(), "found": []}


@given(parsers.parse('el catálogo tiene "{first}" y "{second}"'))
def catalogo_tiene(search_world, first: str, second: str):
    search_world["products"] = [
        _product(second, "Una mezcla de superfoods verdes."),
        _product(first, "Hecho con harina integral y fermentación lenta."),
    ]


@given("el servicio de embeddings no está disponible")
def embeddings_caidos(search_world):
    search_world["embedding"] = FailingEmbeddingService()


@when(parsers.parse('se busca "{query}"'))
def se_busca(search_world, query: str):
    searcher = ProductSearcher(
        product_repo=CatalogRepository(search_world["products"]),
        embedding_service=search_world["embedding"],
        recommendation_repo=InMemoryRecommendationRepository(),
    )
    user = SimpleNamespace(id="user-1", last_latitude=None, last_longitude=None)
    settings = SimpleNamespace(
        RECOMMENDATION_RADIUS_KM=10,
        RECOMMENDATION_POOL_SIZE=20,
        RECOMMENDATION_FINAL_LIMIT=3,
        RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD=0.3,
    )
    found, _ = asyncio.run(
        searcher.search_and_update_session(
            query=query,
            intent_name="Find product or service",
            user=user,
            settings=settings,
            exclude_ids=[],
            current_session=None,
            is_more_request=False,
        )
    )
    search_world["found"] = [p.name for p in found]


@then(parsers.parse('el bot recomienda "{name}"'))
def recomienda(search_world, name: str):
    assert name in search_world["found"]


@then(parsers.parse('no recomienda "{name}"'))
def no_recomienda(search_world, name: str):
    assert name not in search_world["found"]
