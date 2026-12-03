import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.domain.ports.services import EmbeddingUnavailableError
from app.infrastructure.clients import gemini as gemini_module
from app.infrastructure.clients.embeddings import GeminiEmbeddingService
from app.infrastructure.clients.gemini import GeminiIntentResolver
from app.infrastructure.clients.prompts.hazlo_sano import HazloSanoPromptProvider

_PAYLOAD = {
    "intent": "Find product or service",
    "confidence": 0.9,
    "entities": {"search_terms": ["pan de muerto"]},
    "response_text": "Va.",
    "seeks_product": True,
}


def _resolver() -> GeminiIntentResolver:
    prompt_provider = AsyncMock()
    prompt_provider.build_prompt.return_value = "prompt"
    resolver = GeminiIntentResolver(api_key="fake_key", prompt_provider=prompt_provider, ai_training_log_repo=None)
    response = MagicMock()
    response.text = json.dumps(_PAYLOAD)
    resolver.client = MagicMock()
    resolver.client.aio.models.generate_content = AsyncMock(return_value=response)
    return resolver


async def test_images_in_context_are_sent_to_gemini_with_the_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    downloads: list[str] = []

    async def fake_download(url: str) -> tuple[bytes, str] | None:
        downloads.append(url)
        return b"jpeg-bytes", "image/jpeg"

    monkeypatch.setattr(gemini_module, "_download_image", fake_download)
    resolver = _resolver()

    result = await resolver.resolve("", {"image_urls": ["https://cdn/pan.jpg"]})

    assert downloads == ["https://cdn/pan.jpg"]
    contents = resolver.client.aio.models.generate_content.call_args.kwargs["contents"]
    assert contents[0] == "prompt"
    assert len(contents) == 2
    assert contents[1].inline_data.data == b"jpeg-bytes"
    assert contents[1].inline_data.mime_type == "image/jpeg"
    assert result.entities["search_terms"] == ["pan de muerto"]


async def test_an_image_that_cannot_be_downloaded_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing_download(url: str) -> tuple[bytes, str] | None:
        return None

    monkeypatch.setattr(gemini_module, "_download_image", failing_download)
    resolver = _resolver()

    await resolver.resolve("¿tiene?", {"image_urls": ["https://cdn/caducada.jpg"]})

    assert resolver.client.aio.models.generate_content.call_args.kwargs["contents"] == "prompt"


async def test_without_images_the_prompt_goes_alone() -> None:
    resolver = _resolver()

    await resolver.resolve("hola", {})

    assert resolver.client.aio.models.generate_content.call_args.kwargs["contents"] == "prompt"


async def test_prompt_tells_the_model_about_attached_images() -> None:
    provider = HazloSanoPromptProvider()

    with_image = await provider.build_prompt("", {"image_urls": ["https://cdn/pan.jpg"]})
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
