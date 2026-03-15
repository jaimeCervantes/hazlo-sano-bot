import pytest
from app.infrastructure.clients.prompts.hazlo_sano import HazloSanoPromptProvider
from app.infrastructure.clients.prompts.telegram import TelegramPromptProvider

def test_whatsapp_prompt_contains_whatsapp_format():
    provider = HazloSanoPromptProvider()
    prompt = provider.build_prompt("Hola")
    assert "WhatsApp Format" in prompt
    assert "Telegram Format" not in prompt

def test_telegram_prompt_contains_telegram_format():
    provider = TelegramPromptProvider()
    prompt = provider.build_prompt("Hola")
    assert "Telegram Format" in prompt
    assert "WhatsApp Format" not in prompt
    assert "MarkdownV2" in prompt
