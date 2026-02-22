"""Unit tests for WhatsAppClient.format_whatsapp_number()

The number-formatting logic has country-specific branches (Mexico 521→52,
Argentina 549→54) that caused real bugs in production. These tests are
purely synchronous — no HTTP calls needed.
"""
import pytest
from app.infrastructure.clients.whatsapp import WhatsAppClient


def make_client():
    return WhatsAppClient(api_token="fake", phone_number_id="123")


@pytest.mark.parametrize("raw, expected", [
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
])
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
