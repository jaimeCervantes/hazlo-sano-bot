"""Tests for WhatsAppPayloadParser."""

from app.domain.models.message import MessageChannel
from app.infrastructure.clients.parsers.whatsapp import WhatsAppPayloadParser

VALID_PAYLOAD = {
    "object": "whatsapp_business_account",
    "entry": [
        {
            "id": "123456789",
            "changes": [
                {
                    "value": {
                        "messaging_product": "whatsapp",
                        "contacts": [{"profile": {"name": "Test User"}, "wa_id": "5215551234567"}],
                        "messages": [
                            {
                                "from": "5215551234567",
                                "id": "wamid.abc123",
                                "timestamp": "1620000000",
                                "text": {"body": "Hola bot"},
                                "type": "text",
                            }
                        ],
                    },
                    "field": "messages",
                }
            ],
        }
    ],
}

STATUS_UPDATE_PAYLOAD = {
    "object": "whatsapp_business_account",
    "entry": [
        {
            "id": "123456789",
            "changes": [
                {
                    "value": {
                        "messaging_product": "whatsapp",
                        "statuses": [{"id": "wamid.abc123", "status": "delivered"}],
                    },
                    "field": "messages",
                }
            ],
        }
    ],
}


def test_parse_valid_payload():
    parser = WhatsAppPayloadParser()
    result = parser.parse(VALID_PAYLOAD)
    assert result is not None
    assert result.channel == MessageChannel.WHATSAPP
    assert result.sender_id == "5215551234567"
    assert result.sender_name == "Test User"
    assert result.text == "Hola bot"
    assert result.external_message_id == "wamid.abc123"


def test_parse_status_update_returns_none():
    """Status updates should be silently ignored (return None)."""
    parser = WhatsAppPayloadParser()
    result = parser.parse(STATUS_UPDATE_PAYLOAD)
    assert result is None


def test_parse_empty_payload_returns_none():
    parser = WhatsAppPayloadParser()
    result = parser.parse({})
    assert result is None


def test_parse_malformed_payload_returns_none():
    parser = WhatsAppPayloadParser()
    result = parser.parse({"entry": [{"changes": [{"value": {}}]}]})
    assert result is None
