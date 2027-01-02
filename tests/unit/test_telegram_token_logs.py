"""El token del bot no sale por ningún camino de falla de Telegram.

La API lo lleva en la ruta (`/bot<token>/…`), y `httpx` copia la URL completa en el texto de sus errores HTTP.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable
from functools import partial

import httpx
import pytest

from app.domain.models.product import Product
from app.domain.models.social_post import Network, PublishStatus, SocialPost
from app.infrastructure.clients.social.telegram import TelegramPublisher
from app.infrastructure.clients.telegram import TelegramClient

TOKEN = "7350001:AAH-token-de-prueba-que-no-debe-salir"
PRODUCT = Product(id=uuid.uuid4(), name="Pan de masa madre", price=96.0)

Handler = Callable[[httpx.Request], httpx.Response]
Send = Callable[[TelegramClient], Awaitable[bool]]

SENDS: dict[str, Send] = {
    "mensaje": lambda client: client.send_message("12345", "Hola"),
    "producto": lambda client: client.send_product_message("12345", PRODUCT),
    "opciones": lambda client: client.send_options_message("12345", "¿Cuál?", [{"id": "1", "title": "Pan"}]),
    "consulta": lambda client: client.answer_inline_query("consulta-1", [], None),
}
TYPING: dict[str, Send] = {"escribiendo": lambda client: client._send_typing_indicator("12345")}


def _rejected(request: httpx.Request) -> httpx.Response:
    return httpx.Response(400, json={"ok": False, "error_code": 400, "description": "Bad Request: chat not found"})


def _unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(f"no route to {request.url}", request=request)


@pytest.fixture
def telegram_answers(monkeypatch: pytest.MonkeyPatch) -> Callable[[Handler], None]:
    """Peticiones reales de `httpx` contra una API simulada: el texto del error es el de verdad."""
    real_client = httpx.AsyncClient

    def answer_with(handler: Handler) -> None:
        monkeypatch.setattr(httpx, "AsyncClient", partial(real_client, transport=httpx.MockTransport(handler)))

    return answer_with


def _errors(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR]


@pytest.mark.parametrize("send", SENDS.values(), ids=SENDS.keys())
async def test_a_rejected_send_logs_the_http_code_but_not_the_token(
    send: Send, telegram_answers: Callable[[Handler], None], caplog: pytest.LogCaptureFixture
) -> None:
    telegram_answers(_rejected)

    with caplog.at_level(logging.DEBUG):
        assert await send(TelegramClient(TOKEN)) is False

    assert TOKEN not in caplog.text
    assert any("HTTP 400" in error for error in _errors(caplog))


@pytest.mark.parametrize("send", [*SENDS.values(), *TYPING.values()], ids=[*SENDS.keys(), *TYPING.keys()])
async def test_a_network_error_logs_its_type_but_not_the_token(
    send: Send, telegram_answers: Callable[[Handler], None], caplog: pytest.LogCaptureFixture
) -> None:
    telegram_answers(_unreachable)

    with caplog.at_level(logging.DEBUG):
        assert await send(TelegramClient(TOKEN)) is False

    assert TOKEN not in caplog.text
    assert any("ConnectError" in error for error in _errors(caplog))


async def test_a_failed_publication_does_not_save_the_token(telegram_answers: Callable[[Handler], None]) -> None:
    """`error` se guarda en la base y `scripts/publish.py` lo imprime."""
    telegram_answers(_unreachable)

    result = await TelegramPublisher(TOKEN, "@canal").publish(
        SocialPost(id="post-1", body="Hola", targets=[Network.TELEGRAM]), media=None
    )

    assert result.status is PublishStatus.FAILED
    assert result.error == "ConnectError"


async def test_a_rejected_publication_still_says_why(telegram_answers: Callable[[Handler], None]) -> None:
    telegram_answers(_rejected)

    result = await TelegramPublisher(TOKEN, "@canal").publish(
        SocialPost(id="post-1", body="Hola", targets=[Network.TELEGRAM]), media=None
    )

    assert result.status is PublishStatus.FAILED
    assert result.error == "sendMessage: Bad Request: chat not found"
