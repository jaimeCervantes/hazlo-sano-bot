import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.models import intent as intent_models
from app.domain.models import message as message_models
from app.domain.ports import repositories, services
from app.infrastructure.db.models import recommendation as recommendation_models

logger = logging.getLogger(__name__)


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

        # El botón de confirmación que sigue al consejo de un pilar. Se resuelve sin llamar al
        # LLM, igual que "más opciones": la persona ya dijo que sí apretando el botón, no hace
        # falta pedirle a Gemini que lo reinterprete.
        if msg.callback_data == "confirm_advice_search":
            intent_result = intent_models.IntentResult(intent="Confirmation", confidence=1.0, response_text="")

        if is_button_more:
            last_rec = await self.recommendation_repo.get_last_by_user(user.id)
            if last_rec:
                created_at = getattr(last_rec, "created_at", None)
                if isinstance(created_at, datetime):
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=UTC)
                    if (datetime.now(UTC) - created_at) < timedelta(hours=1):
                        current_session = last_rec
                        product_ids = getattr(last_rec, "product_ids", [])
                        if isinstance(product_ids, list):
                            exclude_ids = [uuid.UUID(str(pid)) for pid in product_ids]

                        intent_result = intent_models.IntentResult(
                            intent=last_rec.intent, confidence=1.0, response_text=""
                        )
                        logger.info(
                            "Resuming session via button: %s (intent: %s)", current_session.id, intent_result.intent
                        )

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

        if not is_more_request and msg.channel != message_models.MessageChannel.TELEGRAM:
            is_more_request = any(kw in msg.text.lower() for kw in ["más", "more", "otros", "otras", "dame más"])

        if not current_session:
            last_rec = await self.recommendation_repo.get_last_by_user(user.id)
            if last_rec:
                created_at = getattr(last_rec, "created_at", None)
                if isinstance(created_at, datetime):
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=UTC)

                    is_recent = (datetime.now(UTC) - created_at) < timedelta(hours=1)

                    should_resume = is_more_request or (
                        msg.channel != message_models.MessageChannel.TELEGRAM
                        and last_rec.intent == intent_result.intent
                    )

                    if is_recent and should_resume:
                        current_session = last_rec
                        product_ids = getattr(last_rec, "product_ids", [])
                        if isinstance(product_ids, list):
                            exclude_ids = [uuid.UUID(str(pid)) for pid in product_ids]
                            logger.info(
                                "Reusing session %s via heuristic (excludes=%d)", current_session.id, len(exclude_ids)
                            )

        return current_session, exclude_ids, intent_result, is_more_request, response_text
