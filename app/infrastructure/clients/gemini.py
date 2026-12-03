import json
import logging
import re
import time
import traceback
import unicodedata
import uuid
from datetime import datetime
from typing import Any

import httpx
from google import genai
from google.genai import types

from app.domain.models.ai_log import AiTrainingLog
from app.domain.models.intent import IntentResult
from app.domain.ports.repositories import AiTrainingLogRepository
from app.domain.ports.services import IntentResolver, PromptProvider
from app.infrastructure.intents_dicts import _DEFAULT_RESPONSE, _INTENT_KEYWORDS, _INTENT_RESPONSES

logger = logging.getLogger(__name__)

# Valid JSON escape characters (after the backslash)
_VALID_JSON_ESCAPES = set('"\\\\/bfnrtu')


def _sanitize_json(raw: str) -> str:
    """Remove invalid backslash-escapes that Gemini sometimes emits (e.g. MarkdownV2 \\. \\! \\-)."""

    def _fix(match: re.Match) -> str:
        char_after = match.group(1)
        if char_after in _VALID_JSON_ESCAPES:
            return match.group(0)  # keep valid escapes
        return char_after  # drop the backslash

    return re.sub(r"\\(.)", _fix, raw)


def _parse_first_json_object(raw: str) -> dict[str, Any]:
    """Parse the first JSON value and ignore anything Gemini appends after it.

    The model sometimes emits a valid object followed by a second object or loose text, which
    `json.loads` rejects as "Extra data" and sends every message to the keyword fallback.
    """
    text = _sanitize_json(raw).lstrip()
    response_json, end = json.JSONDecoder().raw_decode(text)
    trailing = text[end:].strip()
    if trailing:
        logger.warning("Gemini appended data after the JSON response; ignoring it: %r", trailing[:500])
    return response_json


# Las imágenes de un mensaje: la captura de una publicación cabe de sobra en estos límites.
_MAX_IMAGES = 3
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_IMAGE_TIMEOUT_S = 10.0


async def _download_image(url: str) -> tuple[bytes, str] | None:
    """Bytes y tipo de la imagen, o None si no se pudo bajar (enlace caducado, red, no es imagen)."""
    try:
        async with httpx.AsyncClient(timeout=_IMAGE_TIMEOUT_S, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()
    except httpx.HTTPError as error:
        logger.warning("Could not download image for Gemini: %s", error)
        return None

    mime_type = response.headers.get("content-type", "").split(";")[0].strip()
    if not mime_type.startswith("image/") or len(response.content) > _MAX_IMAGE_BYTES:
        logger.warning("Skipping attachment (type=%r, %d bytes)", mime_type, len(response.content))
        return None
    return response.content, mime_type


async def _with_images(prompt: str, image_urls: list[str]) -> str | list[Any]:
    """El prompt solo o, si hay imágenes que se pudieron bajar, el prompt seguido de ellas."""
    parts: list[Any] = []
    for url in image_urls[:_MAX_IMAGES]:
        downloaded = await _download_image(url)
        if downloaded:
            data, mime_type = downloaded
            parts.append(types.Part.from_bytes(data=data, mime_type=mime_type))
    return [prompt, *parts] if parts else prompt


# El mismo default que `Settings.GEMINI_MODEL`. `lite`, no `live`: los modelos Live solo
# hablan por WebSocket y rechazan el `generate_content` de abajo con un 400.
DEFAULT_MODEL = "gemini-3.1-flash-lite-preview"


class GeminiIntentResolver(IntentResolver):
    def __init__(
        self,
        api_key: str,
        prompt_provider: PromptProvider,
        ai_training_log_repo: AiTrainingLogRepository,
        model: str | None = None,
    ):
        self.client = genai.Client(api_key=api_key)
        self.prompt_provider = prompt_provider
        self.ai_training_log_repo = ai_training_log_repo
        self.model_name = model or DEFAULT_MODEL

    async def resolve(self, text: str, context: dict[str, Any] | None = None) -> IntentResult:
        start_time = time.time()
        prompt = await self.prompt_provider.build_prompt(text, context)
        response_json = {}
        tokens_used = 0
        response_text = ""

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=await _with_images(prompt, (context or {}).get("image_urls") or []),
                config={
                    "response_mime_type": "application/json",
                },
            )

            response_json = _parse_first_json_object(response.text)
            response_text = response_json.get("response_text", "")

            if hasattr(response, "usage_metadata"):
                tokens_used = getattr(response.usage_metadata, "total_token_count", 0)

            result = IntentResult(
                intent=response_json.get("intent", "unknown"),
                confidence=response_json.get("confidence", 0.0),
                entities=response_json.get("entities", {}),
                response_text=response_text,
                seeks_product=bool(response_json.get("seeks_product", False)),
            )

            latency = int((time.time() - start_time) * 1000)

            if self.ai_training_log_repo:
                user_id = context.get("user_id") if context else None
                log_entry = AiTrainingLog(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    user_query=text,
                    prompt_used=prompt,
                    model_name=self.model_name,
                    raw_response=response_json,
                    response_text=response_text,
                    latency_ms=latency,
                    tokens_used=tokens_used,
                    created_at=datetime.now(),
                )
                await self.ai_training_log_repo.create(log_entry)

            return result
        except Exception:
            logger.error(f"Gemini resolution failed: {traceback.format_exc()}")
            return await StubIntentResolver().resolve(text, context)


class StubIntentResolver(IntentResolver):
    """Keyword-based intent resolver (Fallback)."""

    async def resolve(self, text: str, context: dict[str, Any] | None = None) -> IntentResult:
        normalised = _normalise(text)

        for intent, keywords in _INTENT_KEYWORDS.items():
            for keyword in keywords:
                if keyword in normalised:
                    return IntentResult(intent=intent, confidence=1.0, response_text=_INTENT_RESPONSES[intent])

        return IntentResult(intent="unknown", confidence=0.0, response_text=_DEFAULT_RESPONSE)


def _normalise(text: str) -> str:
    """Convert to lowercase and remove accents for easier string matching."""
    if not text:
        return ""
    text = text.lower()
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
