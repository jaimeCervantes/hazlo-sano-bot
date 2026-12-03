import json
import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.domain.ports.services import EmbeddingUnavailableError, ImageFetcher
from app.infrastructure.clients.embeddings import GeminiEmbeddingService
from app.infrastructure.clients.gemini import GeminiIntentResolver
from app.infrastructure.clients.prompts.hazlo_sano import HazloSanoPromptProvider
from app.infrastructure.clients.prompts.telegram import TelegramPromptProvider

_PAYLOAD = {
    "intent": "Find product or service",
    "confidence": 0.9,
    "entities": {"search_terms": ["pan de muerto"]},
    "response_text": "Va.",
    "seeks_product": True,
}


class FakeImageFetcher(ImageFetcher):
    def __init__(self, image: tuple[bytes, str] | None):
        self.image = image
        self.refs: list[str] = []

    async def fetch(self, ref: str) -> tuple[bytes, str] | None:
        self.refs.append(ref)
        return self.image


def _resolver(image_fetcher: ImageFetcher | None = None) -> GeminiIntentResolver:
    prompt_provider = AsyncMock()
    prompt_provider.build_prompt.return_value = "prompt"
    resolver = GeminiIntentResolver(
        api_key="fake_key", prompt_provider=prompt_provider, ai_training_log_repo=None, image_fetcher=image_fetcher
    )
    response = MagicMock()
    response.text = json.dumps(_PAYLOAD)
    resolver.client = MagicMock()
    resolver.client.aio.models.generate_content = AsyncMock(return_value=response)
    return resolver


async def test_images_in_context_are_sent_to_gemini_with_the_prompt() -> None:
    fetcher = FakeImageFetcher((b"jpeg-bytes", "image/jpeg"))
    resolver = _resolver(fetcher)

    result = await resolver.resolve("", {"image_refs": ["https://cdn/pan.jpg"]})

    assert fetcher.refs == ["https://cdn/pan.jpg"]
    contents = resolver.client.aio.models.generate_content.call_args.kwargs["contents"]
    assert contents[0] == "prompt"
    assert len(contents) == 2
    assert contents[1].inline_data.data == b"jpeg-bytes"
    assert contents[1].inline_data.mime_type == "image/jpeg"
    assert result.entities["search_terms"] == ["pan de muerto"]


async def test_an_image_that_cannot_be_downloaded_is_skipped() -> None:
    resolver = _resolver(FakeImageFetcher(None))

    await resolver.resolve("¿tiene?", {"image_refs": ["https://cdn/caducada.jpg"]})

    assert resolver.client.aio.models.generate_content.call_args.kwargs["contents"] == "prompt"


async def test_only_the_first_three_images_are_fetched() -> None:
    fetcher = FakeImageFetcher((b"jpeg-bytes", "image/jpeg"))
    resolver = _resolver(fetcher)

    await resolver.resolve("", {"image_refs": ["a", "b", "c", "d"]})

    assert fetcher.refs == ["a", "b", "c"]
    assert len(resolver.client.aio.models.generate_content.call_args.kwargs["contents"]) == 4


async def test_a_channel_without_fetcher_says_so_and_sends_the_prompt_alone(caplog: pytest.LogCaptureFixture) -> None:
    resolver = _resolver(image_fetcher=None)

    with caplog.at_level(logging.WARNING):
        await resolver.resolve("", {"image_refs": ["large-1"]})

    assert resolver.client.aio.models.generate_content.call_args.kwargs["contents"] == "prompt"
    assert "no image fetcher" in caplog.text


async def test_without_images_the_prompt_goes_alone() -> None:
    resolver = _resolver()

    await resolver.resolve("hola", {})

    assert resolver.client.aio.models.generate_content.call_args.kwargs["contents"] == "prompt"


async def test_prompt_tells_the_model_about_attached_images() -> None:
    provider = HazloSanoPromptProvider()

    with_image = await provider.build_prompt("", {"image_refs": ["https://cdn/pan.jpg"]})
    without_image = await provider.build_prompt("hola", {})

    assert "1 image" in with_image
    assert "1 image" not in without_image
    assert "needs_product_name" in without_image


async def test_embedding_failure_raises_instead_of_returning_a_zero_vector() -> None:
    service = GeminiEmbeddingService(api_key="fake_key")
    service.client = MagicMock()
    service.client.aio.models.embed_content = AsyncMock(side_effect=RuntimeError("402 RESOURCE_EXHAUSTED"))

    with pytest.raises(EmbeddingUnavailableError):
        await service.generate_embedding("pan de masa madre")


async def test_telegram_prompt_carries_the_same_image_rules() -> None:
    """Telegram arma su propio prompt; las reglas que dependen del código tienen que ir también ahí."""
    provider = TelegramPromptProvider()

    with_image = await provider.build_prompt("", {"image_refs": ["large-1"]})
    without_image = await provider.build_prompt("hola", {})

    assert "1 image" in with_image
    assert "1 image" not in without_image
    assert "needs_product_name" in without_image
