import asyncio
import uuid
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.infrastructure.clients.telegram import TelegramClient, escape_markdown_v2
from app.domain.models.product import Product

def make_client():
    return TelegramClient(bot_token="fake_token")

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
        name="Special Product!", # Has ! which must be escaped
        price=99.99,
        description="Great. Amazing-Deal", # Has . and - which must be escaped
        image_url="http://example.com/img.jpg"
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
    
    with patch("app.infrastructure.clients.telegram.TelegramClient._keep_typing_alive", return_value=AsyncMock()) as mock_loop:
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
