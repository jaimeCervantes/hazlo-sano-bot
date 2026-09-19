"""Unit tests for WhatsAppClient.format_whatsapp_number()

The number-formatting logic has country-specific branches (Mexico 521→52,
Argentina 549→54) that caused real bugs in production. These tests are
purely synchronous — no HTTP calls needed.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.domain.models.product import Product
from app.domain.models.product_caption import CAPTION_LIMIT
from app.infrastructure.clients.whatsapp import WhatsAppClient


def make_client():
    return WhatsAppClient(api_token="fake", phone_number_id="123")


@pytest.mark.asyncio
@patch("app.infrastructure.clients.whatsapp.httpx.AsyncClient")
async def test_whatsapp_send_product_message(mock_async_client_class):
    # Setup mock HTTP response
    from unittest.mock import MagicMock

    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()

    # Setup mock HTTP client instance
    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response

    # The context manager (__aenter__ and __aexit__) needs to be properly mocked
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    client = make_client()

    test_product = Product(
        id=uuid.uuid4(),
        name="Mock Product",
        price=120.50,
        description="A great mock product",
        image_url="https://mock.com/image.jpg",
        product_url="https://amazon.com/mock-product",
    )

    result = await client.send_product_message("5215559001234", test_product)

    assert result is True

    # Verify the payload
    mock_client_instance.post.assert_awaited_once()
    args, kwargs = mock_client_instance.post.call_args
    payload = kwargs["json"]

    assert payload["messaging_product"] == "whatsapp"
    assert payload["to"] == "525559001234"  # Format number is applied
    assert payload["type"] == "image"
    assert payload["image"]["link"] == "https://mock.com/image.jpg"
    assert "*Mock Product*" in payload["image"]["caption"]
    assert "A great mock product" in payload["image"]["caption"]
    assert "*Precio: $120.50*" in payload["image"]["caption"]
    assert "https://amazon.com/mock-product" in payload["image"]["caption"]


@pytest.mark.asyncio
@patch("app.infrastructure.clients.whatsapp.httpx.AsyncClient")
async def test_a_relative_image_is_swapped_for_the_default_not_sent_raw(mock_async_client_class):
    """WhatsApp descarga la imagen: con "/logo.webp" rechaza el mensaje entero."""
    from unittest.mock import MagicMock

    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    product = Product(id=uuid.uuid4(), name="Pan de Masa Madre Natural", price=96.0, image_url="/logo.webp")

    await make_client().send_product_message("5215559001234", product)

    _args, kwargs = mock_client_instance.post.call_args
    link = kwargs["json"]["image"]["link"]
    assert link != "/logo.webp"
    assert link.startswith("https://")


@pytest.mark.asyncio
@patch("app.infrastructure.clients.whatsapp.httpx.AsyncClient")
async def test_a_product_still_arrives_as_text_when_the_image_cannot_be_sent(mock_async_client_class):
    """La recomendación vale más que su foto: antes se devolvía False y se perdía."""
    import httpx

    mock_client_instance = AsyncMock()
    mock_client_instance.post.side_effect = httpx.ConnectError("boom")
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    client = make_client()
    product = Product(id=uuid.uuid4(), name="Pan de Masa Madre Natural", price=96.0)

    with patch.object(client, "send_message", new=AsyncMock(return_value=True)) as fallback:
        result = await client.send_product_message("5215559001234", product)

    assert result is True
    fallback.assert_awaited_once()
    assert "Pan de Masa Madre Natural" in fallback.await_args.args[1]


@pytest.mark.parametrize(
    "raw, expected",
    [
        # Mexico: 521 + 10 digits (13 total) → 52 + 10 digits
        ("5215559001234", "525559001234"),
        # Argentina: 549 + 10 digits (13 total) → 54 + 10 digits
        ("5491156781234", "541156781234"),
        # Already in correct format — must not be modified
        ("525559001234", "525559001234"),
        # Strips non-digit chars; result is 12 digits (doesn't hit 521→52 branch which needs 13)
        ("+52 155 900 1234", "521559001234"),
        # Short/plain number — passes through unchanged
        ("1234567890", "1234567890"),
    ],
)
def test_format_whatsapp_number(raw, expected):
    client = make_client()
    assert client.format_whatsapp_number(raw) == expected


def test_format_whatsapp_number_mexico_13_digits():
    """521xxxxxxxxxx (13 digits) must become 52xxxxxxxxxx (12 digits)."""
    client = make_client()
    result = client.format_whatsapp_number("5215559001234")
    assert result == "525559001234"
    assert len(result) == 12


def test_format_whatsapp_number_argentina_13_digits():
    """5491xxxxxxxxx (13 digits) must become 541xxxxxxxxx (12 digits)."""
    client = make_client()
    result = client.format_whatsapp_number("5491156781234")
    assert result == "541156781234"
    assert len(result) == 12


def test_format_whatsapp_number_strips_special_chars():
    """Non-digit chars (spaces, +, dashes) should be stripped before processing."""
    client = make_client()
    result = client.format_whatsapp_number("+52-155-590-01234")
    assert result.isdigit()


@pytest.mark.asyncio
@patch("app.infrastructure.clients.whatsapp.httpx.AsyncClient")
async def test_el_enlace_de_compra_sobrevive_a_una_descripcion_larga(mock_async_client_class):
    """El recorte era `caption[:1024]` aplicado DESPUÉS de pegar el enlace.

    Así, en los productos con descripción larga —los mismos 66 que en Telegram perdían la foto—
    lo primero que se perdía aquí era el enlace de compra, que es lo último del texto. El caption
    sí cabía, pero llegaba sin el botón que lleva a comprar.
    """
    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(return_value={})

    mock_client_instance = AsyncMock()
    mock_client_instance.post.return_value = mock_response
    mock_async_client_class.return_value.__aenter__.return_value = mock_client_instance

    largo = Product(
        id=uuid.uuid4(),
        name="Miel de Abeja Apis Dorada 1 litro",
        price=350.0,
        description="miel multiflora de Tezonapa " * 200,
        image_url="https://storage.googleapis.com/products/miel.webp",
        product_url="https://tienda.example/miel",
    )
    await make_client().send_product_message("5215550000000", largo)

    _args, kwargs = mock_client_instance.post.call_args
    caption = kwargs["json"]["image"]["caption"]

    assert len(caption) <= CAPTION_LIMIT
    assert "tienda.example/miel" in caption, "el enlace de compra se perdio en el recorte"
    assert "Precio" in caption
