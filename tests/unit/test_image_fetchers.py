"""Los descargadores de imágenes de cada canal.

El de Telegram es el delicado: el enlace de descarga lleva el token del bot, y un `httpx.HTTPError`
escribe la URL en su mensaje. Por eso cada falla se revisa también en los registros.
"""

import logging

import httpx
import pytest

from app.infrastructure.clients.images import MAX_IMAGE_BYTES, HttpImageFetcher, TelegramImageFetcher

TOKEN = "7350001:AAH-token-de-prueba-que-no-debe-salir"
JPEG = b"\xff\xd8\xff\xe0 foto"


def _get_file(file_size: int = len(JPEG), file_path: str = "photos/file_9.jpg") -> httpx.Response:
    result = {"file_id": "large-1", "file_unique_id": "u", "file_size": file_size, "file_path": file_path}
    return httpx.Response(200, json={"ok": True, "result": result})


def _fetcher(handler) -> TelegramImageFetcher:
    return TelegramImageFetcher(TOKEN, transport=httpx.MockTransport(handler))


async def test_telegram_asks_for_the_file_and_downloads_it() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path.endswith("/getFile"):
            assert request.url.params["file_id"] == "large-1"
            return _get_file()
        return httpx.Response(200, content=JPEG, headers={"content-type": "image/jpeg"})

    assert await _fetcher(handler).fetch("large-1") == (JPEG, "image/jpeg")
    assert seen == [f"/bot{TOKEN}/getFile", f"/file/bot{TOKEN}/photos/file_9.jpg"]


async def test_telegram_photo_served_as_octet_stream_is_still_a_jpeg() -> None:
    """Telegram sirve los archivos como `application/octet-stream`; las fotos siempre son JPEG."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getFile"):
            return _get_file()
        return httpx.Response(200, content=JPEG, headers={"content-type": "application/octet-stream"})

    assert await _fetcher(handler).fetch("large-1") == (JPEG, "image/jpeg")


async def test_telegram_refuses_a_file_it_does_not_know(caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"ok": False, "error_code": 400, "description": "Bad Request: invalid file_id"})

    with caplog.at_level(logging.DEBUG):
        assert await _fetcher(handler).fetch("caducado") is None

    assert "caducado" in caplog.text
    assert TOKEN not in caplog.text


async def test_telegram_download_failure_does_not_log_the_token(caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getFile"):
            return _get_file()
        return httpx.Response(502)

    with caplog.at_level(logging.DEBUG):
        assert await _fetcher(handler).fetch("large-1") is None

    assert caplog.records, "la falla debe quedar registrada"
    assert TOKEN not in caplog.text


async def test_telegram_network_error_does_not_log_the_token(caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"no route to {request.url}", request=request)

    with caplog.at_level(logging.DEBUG):
        assert await _fetcher(handler).fetch("large-1") is None

    assert caplog.records, "la falla debe quedar registrada"
    assert TOKEN not in caplog.text


async def test_telegram_skips_a_photo_too_big_without_downloading_it() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return _get_file(file_size=MAX_IMAGE_BYTES + 1)

    assert await _fetcher(handler).fetch("large-1") is None
    assert seen == [f"/bot{TOKEN}/getFile"]


async def test_http_fetcher_downloads_a_public_image() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=JPEG, headers={"content-type": "image/png; charset=binary"})

    fetcher = HttpImageFetcher(transport=httpx.MockTransport(handler))

    assert await fetcher.fetch("https://cdn/pan.png") == (JPEG, "image/png")


async def test_http_fetcher_skips_what_is_not_an_image() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})

    fetcher = HttpImageFetcher(transport=httpx.MockTransport(handler))

    assert await fetcher.fetch("https://cdn/login") is None


async def test_http_fetcher_skips_an_expired_link() -> None:
    fetcher = HttpImageFetcher(transport=httpx.MockTransport(lambda request: httpx.Response(403)))

    assert await fetcher.fetch("https://cdn/caducada.jpg") is None


async def test_telegram_garbled_answer_is_a_failed_download(caplog: pytest.LogCaptureFixture) -> None:
    """Una respuesta rota no puede tumbar la consulta al modelo: se sigue sin la imagen."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"{no es json", headers={"content-type": "application/json"})

    with caplog.at_level(logging.DEBUG):
        assert await _fetcher(handler).fetch("large-1") is None

    assert "large-1" in caplog.text
    assert TOKEN not in caplog.text
