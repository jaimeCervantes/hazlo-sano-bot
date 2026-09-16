import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.models import intent as intent_models
from app.domain.models import message as message_models
from app.domain.ports import repositories, services
from app.infrastructure.db.models import recommendation as recommendation_models

from .offer import CONFIRMATION_INTENT, OFFER_CALLBACK, OFFER_TTL, is_affirmative

logger = logging.getLogger(__name__)

# Cuánto sigue viva una sesión de recomendación. Era un literal repetido en dos sitios de este
# archivo; la oferta de catálogo comparte la misma ventana a propósito (ver `offer.OFFER_TTL`).
_SESSION_TTL = timedelta(hours=1)


def _age(recommendation: Any) -> timedelta | None:
    """La edad de una sesión, o None si no se puede saber."""
    created_at = getattr(recommendation, "created_at", None)
    if not isinstance(created_at, datetime):
        return None
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - created_at


def _is_live(recommendation: Any, ttl: timedelta) -> bool:
    age = _age(recommendation)
    return age is not None and age < ttl


def _seen_ids(recommendation: Any) -> list[uuid.UUID]:
    product_ids = getattr(recommendation, "product_ids", [])
    if not isinstance(product_ids, list):
        return []
    return [uuid.UUID(str(pid)) for pid in product_ids]


def _is_pending_offer(recommendation: Any) -> bool:
    """Una oferta hecha y sin contestar: se preguntó, y todavía nadie dijo que sí."""
    return getattr(recommendation, "accepted_at", None) is None


def _intent_of(recommendation: Any) -> intent_models.IntentResult:
    """La intención que abrió la sesión, no la del mensaje que la reanuda.

    Quien pulsa un botón o escribe «dale» no está pidiendo consejo de sueño: está contestando a lo
    que se le preguntó. La consulta que vale para buscar es la de entonces.
    """
    return intent_models.IntentResult(intent=recommendation.intent, confidence=1.0, response_text="")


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
        bool,
        str | None,
    ]:
        is_button_more = msg.callback_data == "more_recommendations"
        is_button_search = msg.callback_data == OFFER_CALLBACK
        is_more_request = is_button_more
        is_offer_accept = False
        current_session = None
        exclude_ids = []
        intent_result = None
        response_text = None

        last_rec = await self.recommendation_repo.get_last_by_user(user.id)

        if is_button_more and last_rec and _is_live(last_rec, _SESSION_TTL):
            current_session = last_rec
            exclude_ids = _seen_ids(last_rec)
            intent_result = _intent_of(last_rec)
            logger.info("Resuming session via button: %s (intent: %s)", current_session.id, intent_result.intent)
        elif is_button_search and last_rec and _is_live(last_rec, OFFER_TTL) and _is_pending_offer(last_rec):
            current_session = last_rec
            exclude_ids = _seen_ids(last_rec)
            intent_result = _intent_of(last_rec)
            is_offer_accept = True
            logger.info("Catalogue offer accepted via button: %s (intent: %s)", last_rec.id, intent_result.intent)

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
            logger.info("Context: %s", context)
            intent_result = await self.intent_resolver.resolve(msg.text, context)
            logger.info("Resolved intent: %s (confidence: %.2f)", intent_result.intent, intent_result.confidence)

            response_text = intent_result.response_text or "No entendí, ¿podrías repetir?"

            # Un sí contestado a mano. Vale en los tres canales, porque el botón solo existe en
            # Telegram y ni ahí está nadie obligado a pulsarlo.
            if (
                last_rec
                and _is_live(last_rec, OFFER_TTL)
                and _is_pending_offer(last_rec)
                and self._accepts_offer(msg.text, intent_result)
            ):
                current_session = last_rec
                exclude_ids = _seen_ids(last_rec)
                intent_result = _intent_of(last_rec)
                is_offer_accept = True
                # El consejo ya se dio cuando se preguntó; repetirlo ahora sería contestar dos veces
                # a la misma consulta.
                response_text = None
                logger.info("Catalogue offer accepted in text: %s (intent: %s)", last_rec.id, intent_result.intent)

        if not is_more_request and not is_offer_accept and msg.channel != message_models.MessageChannel.TELEGRAM:
            is_more_request = any(kw in msg.text.lower() for kw in ["más", "more", "otros", "otras", "dame más"])

        if not current_session and last_rec and _is_live(last_rec, _SESSION_TTL):
            should_resume = is_more_request or (
                msg.channel != message_models.MessageChannel.TELEGRAM and last_rec.intent == intent_result.intent
            )

            if should_resume:
                current_session = last_rec
                exclude_ids = _seen_ids(last_rec)
                logger.info("Reusing session %s via heuristic (excludes=%d)", current_session.id, len(exclude_ids))

        return current_session, exclude_ids, intent_result, is_more_request, is_offer_accept, response_text

    @staticmethod
    def _accepts_offer(text: str, intent_result: intent_models.IntentResult) -> bool:
        """Las dos vías para decir que sí, porque ninguna basta sola.

        La lista de palabras no cubre «de acuerdo» ni «me parece bien»; la clasificación del modelo
        se equivoca con «va» y con «sale», que aquí significan sí y en otro contexto no.
        """
        if intent_result.intent == CONFIRMATION_INTENT and intent_result.confidence > 0.5:
            return True
        return is_affirmative(text)
