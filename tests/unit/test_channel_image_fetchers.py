"""Cada canal arma su resolvedor con el descargador que sabe bajar sus imágenes.

Si un canal se queda sin el suyo, sus imágenes dejan de llegar al modelo y solo queda un aviso en el
registro: por eso se fija aquí.
"""

from app.api import dependencies
from app.infrastructure.clients.gemini import GeminiIntentResolver
from app.infrastructure.clients.images import HttpImageFetcher, TelegramImageFetcher


async def test_messenger_downloads_public_links(test_settings) -> None:
    resolver = await dependencies.get_facebook_intent_resolver(test_settings, None, None)

    assert isinstance(resolver, GeminiIntentResolver)
    assert isinstance(resolver.image_fetcher, HttpImageFetcher)


async def test_telegram_downloads_with_its_bot(test_settings) -> None:
    test_settings.TELEGRAM_BOT_TOKEN = "7350001:AAH-token-de-prueba"

    resolver = await dependencies.get_telegram_intent_resolver(test_settings, None, None)

    assert isinstance(resolver, GeminiIntentResolver)
    assert isinstance(resolver.image_fetcher, TelegramImageFetcher)


async def test_telegram_without_a_bot_token_has_nothing_to_download_with(test_settings) -> None:
    test_settings.TELEGRAM_BOT_TOKEN = ""

    resolver = await dependencies.get_telegram_intent_resolver(test_settings, None, None)

    assert resolver.image_fetcher is None
