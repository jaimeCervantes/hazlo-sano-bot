import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.infrastructure.clients.gemini import GeminiIntentResolver

_PAYLOAD = {
    "intent": "Find product or service",
    "confidence": 0.92,
    "entities": {"product_name": "huevo"},
    "response_text": "Tenemos huevo de rancho.",
    "seeks_product": True,
}


def _resolver_returning(raw_text: str) -> GeminiIntentResolver:
    prompt_provider = AsyncMock()
    prompt_provider.build_prompt.return_value = "prompt"
    resolver = GeminiIntentResolver(api_key="fake_key", prompt_provider=prompt_provider, ai_training_log_repo=None)

    response = MagicMock()
    response.text = raw_text
    response.usage_metadata.total_token_count = 10
    resolver.client = MagicMock()
    resolver.client.aio.models.generate_content = AsyncMock(return_value=response)
    return resolver


@pytest.mark.parametrize(
    "trailing",
    [
        # Visto en producción (2026-10-20): un objeto válido seguido de otro en la línea 13.
        "\n" + json.dumps({"intent": "Greeting", "confidence": 0.5}),
        "\nEspero que esto te ayude.",
    ],
    ids=["second_object", "trailing_text"],
)
async def test_resolve_uses_first_json_object_when_gemini_appends_extra_data(trailing: str) -> None:
    resolver = _resolver_returning(json.dumps(_PAYLOAD, indent=2) + trailing)

    result = await resolver.resolve("no tienes nada con huevo?")

    assert result.intent == "Find product or service"
    assert result.confidence == 0.92
    assert result.response_text == "Tenemos huevo de rancho."
    assert result.seeks_product is True


async def test_resolve_falls_back_to_stub_when_response_has_no_json() -> None:
    resolver = _resolver_returning("Lo siento, no puedo ayudarte.")

    result = await resolver.resolve("asdf")

    assert result.intent == "unknown"
    assert result.confidence == 0.0
