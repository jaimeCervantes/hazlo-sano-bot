import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.domain.models.product import Product
from app.domain.models.product_caption import CAPTION_LIMIT
from app.infrastructure.clients.telegram import TelegramClient, escape_markdown_v2


def make_client():
    return TelegramClient(bot_token="fake_token")


def a_product(**overrides):
    defaults = {
        "id": uuid.uuid4(),
        "name": "Pan de Masa Madre Natural",
        "price": 96.0,
        "description": "Hogaza de 1 kg",
        "image_url": "https://storage.googleapis.com/products/pan.png",
    }
    return Product(**{**defaults, **overrides})


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_telegram_send_message_uses_markdown_v2(mock_async_client_class):
    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    client = make_client()
    await client.send_message("12345", "Hello World!")

    args, kwargs = mock_client_instance.post.call_args
    payload = kwargs["json"]
    assert payload["parse_mode"] == "MarkdownV2"
    assert payload["text"] == "Hello World\\!"


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_telegram_send_product_message_escapes_content(mock_async_client_class):
    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    client = make_client()
    product = Product(
        id=uuid.uuid4(),
        name="Special Product!",  # Has ! which must be escaped
        price=99.99,
        description="Great. Amazing-Deal",  # Has . and - which must be escaped
        image_url="http://example.com/img.jpg",
    )

    await client.send_product_message("12345", product)

    args, kwargs = mock_client_instance.post.call_args
    payload = kwargs["json"]
    assert payload["parse_mode"] == "MarkdownV2"

    caption = payload["caption"]
    # Check escaping for MarkdownV2
    assert "Special Product\\!" in caption
    assert "Great\\. Amazing\\-Deal" in caption
    assert "$99\\.99" in caption


@pytest.mark.asyncio
async def test_telegram_typing_indicator_lifecycle():
    client = make_client()

    with patch(
        "app.infrastructure.clients.telegram.TelegramClient._keep_typing_alive", return_value=AsyncMock()
    ) as mock_loop:
        # Start the indicator
        await client.start_typing_indicator("12345")

        assert "12345" in client._typing_tasks
        assert not client._typing_tasks["12345"].done()
        mock_loop.assert_called_once_with("12345")

        # Stop the indicator
        await client.stop_typing_indicator("12345")

        assert "12345" not in client._typing_tasks


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_telegram_send_typing_indicator_direct(mock_async_client_class):
    mock_response = AsyncMock()
    mock_response.status_code = 200

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    client = make_client()
    await client._send_typing_indicator("12345")

    args, kwargs = mock_client_instance.post.call_args
    assert "/sendChatAction" in args[0]
    payload = kwargs["json"]
    assert payload["chat_id"] == "12345"
    assert payload["action"] == "typing"


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_a_relative_image_is_swapped_for_the_default_not_sent_raw(mock_async_client_class):
    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    await make_client().send_product_message("12345", a_product(image_url="/logo.webp"))

    _args, kwargs = mock_client_instance.post.call_args
    assert kwargs["json"]["photo"] != "/logo.webp"
    assert kwargs["json"]["photo"].startswith("https://")


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_a_product_still_arrives_as_text_when_the_photo_cannot_be_sent(mock_async_client_class):
    """La recomendación vale más que su foto.

    Antes, un `sendPhoto` rechazado devolvía False y el producto se perdía en silencio: el
    usuario nunca se enteraba de que existía.
    """
    failing = AsyncMock()
    failing.status_code = 400
    failing.raise_for_status = MagicMock(
        side_effect=httpx.HTTPStatusError("bad request", request=MagicMock(), response=MagicMock())
    )

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = failing
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    client = make_client()
    with patch.object(client, "send_message", new=AsyncMock(return_value=True)) as fallback:
        result = await client.send_product_message("12345", a_product())

    assert result is True
    fallback.assert_awaited_once()
    sent_text = fallback.await_args.args[1]
    assert "Pan de Masa Madre Natural" in sent_text
    assert "96.00" in sent_text


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_a_network_error_also_ends_in_the_text_fallback(mock_async_client_class):
    mock_client_instance = AsyncMock()
    mock_client_instance.post.side_effect = httpx.ConnectError("boom")
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    client = make_client()
    with patch.object(client, "send_message", new=AsyncMock(return_value=True)) as fallback:
        result = await client.send_product_message("12345", a_product())

    assert result is True
    fallback.assert_awaited_once()


def test_escape_markdown_v2():
    client = make_client()
    text = "Hello! . - _ * [ ] ( ) ~ ` > # + = | { }"
    expected = "Hello\\! \\. \\- \\_ \\* \\[ \\] \\( \\) \\~ \\` \\> \\# \\+ \\= \\| \\{ \\}"
    assert client._escape_markdown_v2(text) == expected


def test_mixed_formatting_and_plain():
    """AI-generated content with formatting markers AND special chars."""
    text = "Price: $9.99! *Bold* and _italic_ done."
    result = escape_markdown_v2(text)
    # Plain parts: . and ! are escaped, $ is NOT a MarkdownV2 special char
    assert "Price: $9\\.99\\!" in result
    # Formatting preserved
    assert "*Bold*" in result
    assert "_italic_" in result
    assert "done\\." in result


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_una_descripcion_larga_no_tumba_el_envio_de_la_foto(mock_async_client_class):
    """El caso de «Miel de Abeja Apis Dorada»: 1975 caracteres de caption, y Telegram corta en 1024.

    El 400 hacía caer la ficha al camino de texto, así que el producto llegaba **sin su imagen**
    aunque la imagen estuviera perfectamente registrada. Le pasaba a 66 de los 417 productos a la
    venta, que eran justo los mejor descritos.
    """
    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    largo = a_product(name="Miel de Abeja Apis Dorada 1 litro", description="miel multiflora " * 200)
    result = await make_client().send_product_message("12345", largo)

    _args, kwargs = mock_client_instance.post.call_args
    caption = kwargs["json"]["caption"]

    assert result is True
    assert len(caption) <= CAPTION_LIMIT
    assert "Miel de Abeja Apis Dorada" in caption
    assert "96" in caption or "Precio" in caption


@pytest.mark.asyncio
@patch("app.infrastructure.clients.telegram.httpx.AsyncClient")
async def test_el_reintento_sin_markdown_tampoco_se_pasa_del_limite(mock_async_client_class):
    """El reintento reconstruía el caption sin recortarlo, así que volvía a dar 400 por lo mismo.

    Dos llamadas a la API para acabar igual. Ahora el segundo intento sirve para lo que se escribió
    —un problema de escapado— y no se estrella contra el mismo muro.
    """
    fallando = AsyncMock()
    fallando.status_code = 400
    fallando.raise_for_status = MagicMock(
        side_effect=httpx.HTTPStatusError("bad request", request=MagicMock(), response=MagicMock())
    )
    bien = AsyncMock()
    bien.status_code = 200
    bien.raise_for_status = MagicMock()

    mock_client_instance = AsyncMock()
    mock_client_instance.post.side_effect = [fallando, bien]
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    largo = a_product(description="miel multiflora de Tezonapa " * 200)
    result = await make_client().send_product_message("12345", largo)

    assert result is True
    segundo_intento = mock_client_instance.post.call_args_list[1]
    assert len(segundo_intento.kwargs["json"]["caption"]) <= CAPTION_LIMIT
    assert "parse_mode" not in segundo_intento.kwargs["json"]
