"""Unit tests for Telegram payload parser.
"""
import pytest
from app.infrastructure.clients.parsers.telegram import TelegramPayloadParser
from app.domain.models.message import MessageChannel

def test_parse_telegram_text_message():
    payload = {
        "update_id": 10000,
        "message": {
            "message_id": 123,
            "from": {
                "id": 555,
                "is_bot": False,
                "first_name": "Test",
                "last_name": "User",
                "username": "testuser",
                "language_code": "en"
            },
            "chat": {
                "id": 555,
                "first_name": "Test",
                "last_name": "User",
                "username": "testuser",
                "type": "private"
            },
            "date": 1614552000,
            "text": "Hello bot!"
        }
    }
    
    msg = TelegramPayloadParser.parse(payload)
    
    assert msg is not None
    assert msg.channel == MessageChannel.TELEGRAM
    assert msg.sender_id == "555"
    assert msg.sender_name == "Test User"
    assert msg.text == "Hello bot!"
    assert msg.external_message_id == "123"

def test_parse_telegram_invalid_payload():
    payload = {"something": "else"}
    msg = TelegramPayloadParser.parse(payload)
    assert msg is None

def test_parse_telegram_no_text():
    payload = {
        "message": {
            "message_id": 123,
            "from": {"id": 555},
            "chat": {"id": 555},
            # missing text (e.g. a photo without caption, or location)
        }
    }
    msg = TelegramPayloadParser.parse(payload)
    assert msg is None


def test_parse_telegram_location_message():
    """When the user sends a location pin, the parser returns lat/lng and a synthetic text."""
    payload = {
        "update_id": 10001,
        "message": {
            "message_id": 456,
            "from": {
                "id": 555,
                "is_bot": False,
                "first_name": "Test",
                "last_name": "User",
            },
            "chat": {
                "id": 555,
                "type": "private",
            },
            "date": 1614552000,
            "location": {
                "latitude": 19.4326,
                "longitude": -99.1332,
            },
        },
    }

    msg = TelegramPayloadParser.parse(payload)

    assert msg is not None
    assert msg.channel == MessageChannel.TELEGRAM
    assert msg.sender_id == "555"
    assert msg.sender_name == "Test User"
    assert msg.text == "📍 Ubicación compartida"
    assert msg.latitude == pytest.approx(19.4326)
    assert msg.longitude == pytest.approx(-99.1332)
    assert msg.external_message_id == "456"
