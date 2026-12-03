"""Unit tests for Telegram payload parser."""

import pytest

from app.domain.models.message import MessageChannel
from app.infrastructure.clients.parsers.telegram import TelegramPayloadParser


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
                "language_code": "en",
            },
            "chat": {"id": 555, "first_name": "Test", "last_name": "User", "username": "testuser", "type": "private"},
            "date": 1614552000,
            "text": "Hello bot!",
        },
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


def test_parse_telegram_photo_caption_is_the_text():
    """Lo escrito junto a una foto viene en `caption`, no en `text`: antes se perdía el mensaje entero."""
    payload = {
        "update_id": 10002,
        "message": {
            "message_id": 789,
            "from": {"id": 555, "is_bot": False, "first_name": "Test"},
            "chat": {"id": 555, "type": "private"},
            "date": 1614552000,
            "photo": [
                {"file_id": "small", "width": 90, "height": 90},
                {"file_id": "large", "width": 1280, "height": 1280},
            ],
            "caption": "¿tienes pan de masa madre?",
        },
    }

    msg = TelegramPayloadParser.parse(payload)

    assert msg is not None
    assert msg.text == "¿tienes pan de masa madre?"
    assert msg.external_message_id == "789"


def _photo_payload(message_id: int, caption: str | None = None, media_group_id: str | None = None) -> dict:
    message: dict = {
        "message_id": message_id,
        "from": {"id": 555, "is_bot": False, "first_name": "Test"},
        "chat": {"id": 555, "type": "private"},
        "date": 1614552000,
        "photo": [{"file_id": "small", "width": 90, "height": 90}, {"file_id": "large", "width": 1280, "height": 1280}],
    }
    if caption is not None:
        message["caption"] = caption
    if media_group_id is not None:
        message["media_group_id"] = media_group_id
    return {"update_id": 10003, "message": message}


def test_parse_telegram_photo_without_caption_carries_the_largest_size():
    msg = TelegramPayloadParser.parse(_photo_payload(790))

    assert msg is not None
    assert msg.text == ""
    assert msg.image_refs == ["large"]
    assert msg.album_id is None


def test_parse_telegram_photo_with_caption_carries_its_image():
    msg = TelegramPayloadParser.parse(_photo_payload(791, caption="¿tienes este?"))

    assert msg is not None
    assert msg.text == "¿tienes este?"
    assert msg.image_refs == ["large"]


def test_parse_telegram_album_photo_without_caption_says_which_album_it_belongs_to():
    """Cada foto de un álbum llega en su propio aviso; el endpoint las junta por `album_id`."""
    msg = TelegramPayloadParser.parse(_photo_payload(792, media_group_id="album-1"))

    assert msg is not None
    assert msg.text == ""
    assert msg.image_refs == ["large"]
    assert msg.album_id == "album-1"


def test_parse_telegram_album_photo_with_caption_is_handled_with_its_image():
    msg = TelegramPayloadParser.parse(_photo_payload(793, caption="¿tienen estos?", media_group_id="album-1"))

    assert msg is not None
    assert msg.text == "¿tienen estos?"
    assert msg.image_refs == ["large"]
    assert msg.album_id == "album-1"
