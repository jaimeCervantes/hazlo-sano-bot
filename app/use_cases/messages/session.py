import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.models import intent as intent_models
from app.domain.models import message as message_models
from app.domain.ports import repositories, services
from app.infrastructure.db.models import recommendation as recommendation_models

from .offer import CONFIRMATION_INTENT, OFFER_CALLBACK, OFFER_TTL, is_affirmative, is_pending_offer

logger = logging.getLogger(__name__)

# Cuánto sigue viva una sesión de recomendación. Era un literal repetido en dos sitios de este
# archivo; la oferta de catálogo comparte la misma ventana a propósito (ver `offer.OFFER_TTL`).
_SESSION_TTL = timedelta(hours=1)


def _is_live(recommendation: Any, ttl: timedelta) -> bool:
    """Si la sesión sigue dentro de su ventana. Sin fecha utilizable, no se puede afirmar que sí."""
    created_at = getattr(recommendation, "created_at", None)
    if not isinstance(created_at, datetime):
        return False
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    return (datetime.now(UTC) - created_at) < ttl


def _seen_ids(recommendation: Any) -> list[uuid.UUID]:
    """Los productos que esta sesión ya mostró, para no repetirlos."""
    product_ids = getattr(recommendation, "product_ids", [])
    if not isinstance(product_ids, list):
        return []
    return [uuid.UUID(str(pid)) for pid in product_ids]


class SessionResolver:
    def __init__(
        self,
        recommendation_repo: repositories.RecommendationRepository,
        intent_resolver: services.IntentResolver,
        message_repo: repositories.MessageRepository,
    ):
        self.recommendation_repo = recommendation_repo
        self.intent_resolver = intent_resolver
        self.message_repo = message_repo

    async def resolve(
        self,
        msg: message_models.IncomingMessage,
        user: Any,
        settings: Any,
    ) -> tuple[
        recommendation_models.ProductRecommendation | None,
        list[uuid.UUID],
        intent_models.IntentResult | None,
        bool,
        str | None,
    ]:
        is_button_more = msg.callback_data == "more_recommendations"
        is_more_request = is_button_more
        current_session = None
        exclude_ids = []
        intent_result = None
        response_text = None

        # Una sola lectura para las tres decisiones que dependen de ella: reanudar por botón,
        # aceptar la oferta y reutilizar la sesión por heurística.
        last_rec = await self.recommendation_repo.get_last_by_user(user.id)

        # El botón de confirmación que sigue al consejo de un pilar. Se resuelve sin llamar al
        # LLM, igual que "más opciones": la persona ya dijo que sí apretando el botón, no hace
        # falta pedirle a Gemini que lo reinterprete.
        if msg.callback_data == OFFER_CALLBACK:
            intent_result = intent_models.IntentResult(intent=CONFIRMATION_INTENT, confidence=1.0, response_text="")

        if is_button_more and last_rec and _is_live(last_rec, _SESSION_TTL):
            current_session = last_rec
            exclude_ids = _seen_ids(last_rec)
            intent_result = intent_models.IntentResult(intent=last_rec.intent, confidence=1.0, response_text="")
            logger.info("Resuming session via button: %s (intent: %s)", current_session.id, intent_result.intent)

        if not intent_result:
            last_messages = await self.message_repo.get_last_messages(user.id, settings.LAST_MESSAGES_DEPTH)

            context = {
                "user": {"name": user.name, "external_id": user.external_id},
                "last_messages": [
                    {
                        "direction": m.direction.value,
                        "content": m.content,
                        "timestamp": m.timestamp.isoformat() if getattr(m, "timestamp", None) else "",
                    }
                    for m in reversed(last_messages)
                ],
                "has_location": user.last_latitude is not None,
            }
            if msg.image_urls:
                # La captura de una publicación dice qué producto quiere quien escribe «¿tiene?».
                context["image_urls"] = list(msg.image_urls)
            logger.info("Context: %s", context)
            intent_result = await self.intent_resolver.resolve(msg.text, context)
            logger.info("Resolved intent: %s (confidence: %.2f)", intent_result.intent, intent_result.confidence)

            response_text = intent_result.response_text or "No entendí, ¿podrías repetir?"

            # Un sí escrito a mano sobre una oferta que sigue viva. El botón solo existe en
            # Telegram y ni ahí está nadie obligado a pulsarlo, así que en WhatsApp y Facebook
            # escribir «va» es la única forma de aceptar — y el modelo clasifica «va» y «sale»
            # como cualquier cosa menos `Confirmation`. Se fuerza la intención y el orquestador
            # resuelve la oferta por su camino de siempre.
            if (
                intent_result.intent != CONFIRMATION_INTENT
                and last_rec
                and _is_live(last_rec, OFFER_TTL)
                and is_pending_offer(last_rec)
                and is_affirmative(msg.text)
            ):
                logger.info("Catalogue offer accepted in text: %s (intent was %s)", last_rec.id, intent_result.intent)
                intent_result = intent_models.IntentResult(
                    intent=CONFIRMATION_INTENT, confidence=1.0, response_text=intent_result.response_text
                )

        if not is_more_request and msg.channel != message_models.MessageChannel.TELEGRAM:
            is_more_request = any(kw in msg.text.lower() for kw in ["más", "more", "otros", "otras", "dame más"])

        if not current_session and last_rec and _is_live(last_rec, _SESSION_TTL):
            should_resume = is_more_request or (
                msg.channel != message_models.MessageChannel.TELEGRAM and last_rec.intent == intent_result.intent
            )

            if should_resume:
                current_session = last_rec
                exclude_ids = _seen_ids(last_rec)
                logger.info("Reusing session %s via heuristic (excludes=%d)", current_session.id, len(exclude_ids))

        return current_session, exclude_ids, intent_result, is_more_request, response_text
