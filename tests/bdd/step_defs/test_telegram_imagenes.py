"""Escenarios de `features/telegram_imagenes.feature`.

Entran por el webhook de verdad y recorren la tubería real: parser, espera del álbum, caso de uso,
`SessionResolver` y `GeminiIntentResolver` con su `TelegramImageFetcher`. Solo se sustituyen las
fronteras: la API de Telegram responde desde un `httpx.MockTransport`, el modelo es un cliente falso
que devuelve JSON y los repositorios viven en memoria.

Un álbum son varios avisos, uno por foto, con el mismo `media_group_id`, que Telegram manda casi al
mismo tiempo. Por eso sus fotos se mandan en POST paralelos, y el bot espera solo unas centésimas.
"""

import asyncio
import json
import logging
import uuid
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenario, then, when

from app.api import dependencies
from app.domain.models.message import IncomingMessage
from app.domain.models.product import Product
from app.infrastructure.clients.gemini import GeminiIntentResolver
from app.infrastructure.clients.images import TelegramImageFetcher
from app.infrastructure.clients.prompts.telegram import TelegramPromptProvider
from app.use_cases.messages import MessageUseCases
from app.use_cases.messages.albums import AlbumCollector
from tests.mocks import (
    InMemoryMessageRepository,
    InMemoryRecommendationRepository,
    InMemoryUserRepository,
    MockEmbeddingService,
    MockWhatsAppService,
)

FEATURE = "../../../features/telegram_imagenes.feature"

CHAT_ID = 7350001
ALBUM_ID = "13920111522238"
# Un token con forma de token: lo que se busca después es que no aparezca en ningún lado.
BOT_TOKEN = "7350001:AAH-token-de-prueba-que-no-debe-salir"
POSITIONS = {"primera": 0, "segunda": 1, "tercera": 2}

_MODEL_REPLY = {
    "intent": "Find product or service",
    "confidence": 0.9,
    "entities": {"search_terms": ["pan de masa madre"]},
    "response_text": "Mira lo que tenemos.",
    "seeks_product": True,
}


def photo_bytes(file_id: str) -> bytes:
    """Cada foto trae bytes distintos, para saber cuáles llegaron al modelo."""
    return b"\xff\xd8\xff\xe0 " + file_id.encode()


def photo_update(message_id: int, caption: str | None = None, media_group_id: str | None = None) -> dict:
    """Un aviso de Telegram con una foto: la lista trae la misma imagen en tres tamaños."""
    message: dict = {
        "message_id": message_id,
        "from": {"id": CHAT_ID, "is_bot": False, "first_name": "Ana"},
        "chat": {"id": CHAT_ID, "first_name": "Ana", "type": "private"},
        "date": 1764745200,
        "photo": [
            {"file_id": f"small-{message_id}", "file_unique_id": f"s{message_id}", "width": 90, "height": 90},
            {"file_id": f"medium-{message_id}", "file_unique_id": f"m{message_id}", "width": 320, "height": 320},
            {"file_id": f"large-{message_id}", "file_unique_id": f"l{message_id}", "width": 1280, "height": 1280},
        ],
    }
    if caption is not None:
        message["caption"] = caption
    if media_group_id is not None:
        message["media_group_id"] = media_group_id
    return {"update_id": 900000 + message_id, "message": message}


def telegram_api(request: httpx.Request) -> httpx.Response:
    """Lo que contesta la API de Telegram a `getFile` y a la descarga del archivo."""
    if request.url.path.endswith("/getFile"):
        file_id = request.url.params["file_id"]
        result = {"file_id": file_id, "file_unique_id": "u", "file_size": 20, "file_path": f"photos/{file_id}.jpg"}
        return httpx.Response(200, json={"ok": True, "result": result})
    if "/photos/" in request.url.path:
        file_id = request.url.path.rsplit("/", 1)[-1].removesuffix(".jpg")
        return httpx.Response(200, content=photo_bytes(file_id), headers={"content-type": "application/octet-stream"})
    return httpx.Response(404)


class Catalog:
    """Lo que el buscador usa del repositorio de productos."""

    product = Product(id=uuid.uuid4(), name="Pan de Masa Madre Natural", price=96.0, category="Alimentación")

    async def search_semantic(self, *args, **kwargs) -> list[Product]:
        return [self.product]

    async def search_semantic_near(self, *args, **kwargs) -> list[Product]:
        return [self.product]

    async def search_by_text(self, query: str, limit: int = 20) -> list[Product]:
        return [self.product]


class CountingUseCases:
    """El caso de uso real, contando qué mensajes atiende."""

    def __init__(self, use_cases: MessageUseCases):
        self.use_cases = use_cases
        self.handled: list[IncomingMessage] = []

    async def handle(self, msg: IncomingMessage) -> None:
        self.handled.append(msg)
        await self.use_cases.handle(msg)

    async def handle_inline_query(self, msg: IncomingMessage) -> None:
        await self.use_cases.handle_inline_query(msg)


def _resolver() -> GeminiIntentResolver:
    resolver = GeminiIntentResolver(
        api_key="fake_key",
        prompt_provider=TelegramPromptProvider(),
        ai_training_log_repo=None,
        image_fetcher=TelegramImageFetcher(BOT_TOKEN, transport=httpx.MockTransport(telegram_api)),
    )
    reply = MagicMock()
    reply.text = json.dumps(_MODEL_REPLY)
    resolver.client = MagicMock()
    resolver.client.aio.models.generate_content = AsyncMock(return_value=reply)
    return resolver


@scenario(FEATURE, "Una foto con texto se contesta por su texto")
def test_una_foto_con_texto():
    pass


@scenario(FEATURE, "Un álbum con texto recibe una sola respuesta")
def test_un_album_con_texto():
    pass


@scenario(FEATURE, "Una foto sin texto llega al modelo")
def test_una_foto_sin_texto_llega_al_modelo():
    pass


@scenario(FEATURE, "El token del bot no queda guardado ni en los registros")
def test_el_token_no_queda():
    pass


@scenario(FEATURE, "Las fotos de un álbum llegan juntas al modelo")
def test_las_fotos_de_un_album():
    pass


@scenario(FEATURE, "El texto del álbum cuenta aunque no venga en la primera foto")
def test_el_texto_del_album_en_la_segunda():
    pass


@pytest.fixture
def telegram(client: TestClient, caplog: pytest.LogCaptureFixture):
    # Todo lo que se registre, en cualquier nivel: el token no puede aparecer ni en DEBUG.
    caplog.set_level(logging.DEBUG)
    resolver = _resolver()
    message_repo = InMemoryMessageRepository()
    use_cases = CountingUseCases(
        MessageUseCases(
            message_repo=message_repo,
            user_repo=InMemoryUserRepository(),
            messaging_service=MockWhatsAppService(),
            intent_resolver=resolver,
            product_repo=Catalog(),
            order_repo=None,
            embedding_service=MockEmbeddingService(),
            recommendation_repo=InMemoryRecommendationRepository(),
        )
    )
    albums = AlbumCollector(wait_s=0.05)
    client.app.dependency_overrides[dependencies.get_telegram_message_use_cases] = lambda: use_cases
    client.app.dependency_overrides[dependencies.get_telegram_albums] = lambda: albums
    yield {"client": client, "use_cases": use_cases, "resolver": resolver, "messages": message_repo, "log": caplog}
    client.app.dependency_overrides.pop(dependencies.get_telegram_message_use_cases, None)
    client.app.dependency_overrides.pop(dependencies.get_telegram_albums, None)


def post(telegram, update: dict) -> None:
    response = telegram["client"].post("/api/v1/telegram/webhook", json=update)
    assert response.status_code == 200


def post_album(telegram, updates: list[dict]) -> None:
    """Los avisos de un álbum, en paralelo: cada POST termina cuando termina su tarea de fondo."""

    async def send_all() -> list[httpx.Response]:
        transport = httpx.ASGITransport(app=telegram["client"].app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await asyncio.gather(*(client.post("/api/v1/telegram/webhook", json=u) for u in updates))

    assert [r.status_code for r in asyncio.run(send_all())] == [200] * len(updates)


@given("una persona en Telegram")
def una_persona_en_telegram(telegram):
    pass


@when(parsers.parse('manda una foto con el texto "{text}"'))
def manda_foto_con_texto(telegram, text: str):
    post(telegram, photo_update(501, caption=text))


@when(parsers.parse('manda un álbum de {count:d} fotos con el texto "{text}" en la {position}'))
def manda_album_con_texto(telegram, count: int, text: str, position: str):
    with_text = POSITIONS[position]
    updates = [
        photo_update(600 + n, caption=text if n == with_text else None, media_group_id=ALBUM_ID) for n in range(count)
    ]
    post_album(telegram, updates)


@when(parsers.parse("manda un álbum de {count:d} fotos sin texto"))
def manda_album_sin_texto(telegram, count: int):
    post_album(telegram, [photo_update(600 + n, media_group_id=ALBUM_ID) for n in range(count)])


@when("manda una foto sin texto")
def manda_foto_sin_texto(telegram):
    post(telegram, photo_update(701))


@then(parsers.parse('el bot atiende el mensaje "{text}"'))
def atiende_el_mensaje(telegram, text: str):
    assert [m.text for m in telegram["use_cases"].handled] == [text]


@then(parsers.parse("el bot atiende {count:d} mensaje"))
def atiende_n_mensajes(telegram, count: int):
    assert len(telegram["use_cases"].handled) == count


@then("el modelo recibe la imagen junto con el mensaje")
def modelo_recibe_imagen(telegram):
    contents = telegram["resolver"].client.aio.models.generate_content.call_args.kwargs["contents"]
    assert isinstance(contents, list)
    assert [part.inline_data.data for part in contents[1:]] == [photo_bytes("large-701")]
    assert contents[1].inline_data.mime_type == "image/jpeg"


@then(parsers.parse("el modelo recibe las {count:d} imágenes"))
def modelo_recibe_las_imagenes(telegram, count: int):
    generate = telegram["resolver"].client.aio.models.generate_content
    assert generate.call_count == 1
    contents = generate.call_args.kwargs["contents"]
    assert [part.inline_data.data for part in contents[1:]] == [photo_bytes(f"large-{600 + n}") for n in range(count)]


@then("lo guardado del mensaje no contiene el token del bot")
def guardado_sin_token(telegram):
    stored = telegram["messages"].messages
    incoming = stored[0]
    # Lo que sí se guarda es la referencia de Telegram, para poder volver a la foto.
    assert incoming.metadata == {"image_refs": ["large-701"]}
    assert all(BOT_TOKEN not in m.model_dump_json() for m in stored)


@then("los registros no contienen el token del bot")
def registros_sin_token(telegram):
    assert telegram["log"].records, "la prueba no capturó ningún registro"
    assert BOT_TOKEN not in telegram["log"].text
