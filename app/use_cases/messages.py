import contextlib
import logging
import uuid
from datetime import datetime, timedelta, UTC

from app.core.config import get_settings
from app.domain.models import message as message_models
from app.domain.models import user as user_models
from app.domain.models import intent as intent_models
from app.domain.ports import repositories, services

logger = logging.getLogger(__name__)


class MessageUseCases:
    def __init__(
        self,
        message_repo: repositories.MessageRepository,
        user_repo: repositories.UserRepository,
        messaging_service: services.MessagingService,
        intent_resolver: services.IntentResolver,
        product_repo: repositories.ProductRepository,
        order_repo: repositories.OrderRepository,
        embedding_service: services.EmbeddingService,
        recommendation_repo: repositories.RecommendationRepository,
    ):
        self.message_repo = message_repo
        self.user_repo = user_repo
        self.messaging_service = messaging_service
        self.intent_resolver = intent_resolver
        self.product_repo = product_repo
        self.order_repo = order_repo
        self.embedding_service = embedding_service
        self.recommendation_repo = recommendation_repo

    async def handle(self, msg: message_models.IncomingMessage) -> None:
        # 0. Deduplicate
        if msg.external_message_id:
            existing = await self.message_repo.get_by_external_message_id(msg.external_message_id)
            if existing:
                logger.info("Ignoring duplicate message: %s", msg.external_message_id)
                return

        # 1. Get or create user
        user = await self.user_repo.get_by_external_id(msg.sender_id)
        if not user:
            user = await self.user_repo.create(
                user_models.UserBase(external_id=msg.sender_id, name=msg.sender_name)
            )

        # 2. Persist incoming message
        incoming = message_models.MessageBase(
            user_id=user.id,
            type=message_models.MessageType.TEXT,
            content=msg.text,
            direction=message_models.MessageDirection.INCOMING,
            channel=msg.channel,
            external_message_id=msg.external_message_id,
        )
        await self.message_repo.create(incoming)

        # 3. Update user location if provided
        if msg.latitude is not None and msg.longitude is not None:
            await self.user_repo.update_location(user.id, msg.latitude, msg.longitude)
            user.last_latitude = msg.latitude
            user.last_longitude = msg.longitude
            
            # If it's a pure location message (no text), confirm and return
            if not msg.text or msg.text.strip() == "📍 Ubicación compartida":
                await self.messaging_service.send_message(msg.sender_id, "📍 Ubicación recibida. ¿En qué producto puedo ayudarte?")
                return

        # 4. Show typing indicator
        await self.messaging_service.start_typing_indicator(msg.sender_id, msg.external_message_id)

        settings = get_settings()
        try:
            # 5. Detect and Load Session Early if it's a Button Request
            # This allows skipping AI chatter for direct button clicks
            is_button_more = (msg.callback_data == "more_recommendations")
            is_more_request = is_button_more
            current_session = None
            exclude_ids = []
            intent_result = None
            response_text = None

            if is_button_more:
                last_rec = await self.recommendation_repo.get_last_by_user(user.id)
                if last_rec:
                    # Time check for session validity (1 hour)
                    created_at = getattr(last_rec, "created_at", None)
                    if isinstance(created_at, datetime):
                        if created_at.tzinfo is None:
                            created_at = created_at.replace(tzinfo=UTC)
                        if (datetime.now(UTC) - created_at) < timedelta(hours=1):
                            current_session = last_rec
                            product_ids = getattr(last_rec, "product_ids", [])
                            if isinstance(product_ids, list):
                                exclude_ids = [uuid.UUID(str(pid)) for pid in product_ids]
                            
                            # Create a virtual intent result based on the session
                            intent_result = intent_models.IntentResult(
                                intent=last_rec.intent,
                                confidence=1.0,
                                response_text="" # Skip AI response
                            )
                            logger.info("Resuming session via button: %s (intent: %s)", current_session.id, intent_result.intent)

            # 6. Resolve intent (using history for context) - ONLY if not a button click
            last_messages = await self.message_repo.get_last_messages(user.id, settings.LAST_MESSAGES_DEPTH)

            if not intent_result:
                context = {
                    "user": {"name": user.name, "external_id": user.external_id},
                    "history": [
                        {"role": m.direction.value, "content": m.content} for m in reversed(last_messages)
                    ],
                    "has_location": user.last_latitude is not None,
                }

                intent_result = await self.intent_resolver.resolve(msg.text, context)
                logger.info("Resolved intent: %s (confidence: %.2f)", intent_result.intent, intent_result.confidence)

                # ── Send main text reply (Greeting/Context from AI) ──────────────
                response_text = intent_result.response_text or "No entendí, ¿podrías repetir?"
                await self.messaging_service.send_message(msg.sender_id, response_text)

            # 7. Process based on intent and sessions
            product_related_intents = [
                "Find product or service",
                "Sleep and rest",
                "Natural and nutritious food",
                "Conscious movement and exercise",
                "Emotional and psychological health",
            ]

            # Heuristic detection for non-Telegram channels if not already identified
            if not is_more_request and msg.channel != message_models.MessageChannel.TELEGRAM:
                is_more_request = any(
                    kw in msg.text.lower() for kw in ["más", "more", "otros", "otras", "dame más"]
                )

            # If not already resumed via button, check heuristic session resumption
            if not current_session:
                last_rec = await self.recommendation_repo.get_last_by_user(user.id)
                if last_rec:
                    created_at = getattr(last_rec, "created_at", None)
                    if isinstance(created_at, datetime):
                        if created_at.tzinfo is None:
                            created_at = created_at.replace(tzinfo=UTC)
                        
                        is_recent = (datetime.now(UTC) - created_at) < timedelta(hours=1)
                        
                        # Use session IF:
                        # 1. It's a heuristic "more" request (non-Telegram)
                        # 2. It's a similar intent (non-Telegram only)
                        should_resume = is_more_request or (
                            msg.channel != message_models.MessageChannel.TELEGRAM 
                            and last_rec.intent == intent_result.intent
                        )

                        if is_recent and should_resume:
                            current_session = last_rec
                            product_ids = getattr(last_rec, "product_ids", [])
                            if isinstance(product_ids, list):
                                exclude_ids = [uuid.UUID(str(pid)) for pid in product_ids]
                                logger.info("Reusing session %s via heuristic (excludes=%d)", current_session.id, len(exclude_ids))

            if (
                len(last_messages) >= 1
                and (intent_result.intent in product_related_intents or is_more_request)
                and intent_result.confidence > 0.5
            ):
                # ── Semantic Search & Rich Multimedia Follow-up ──────────────────
                # Use current query or last query if it's a "more" request
                search_query = msg.text if not is_more_request else (current_session.query if current_session else msg.text)
                full_search_text = f"{search_query}. {intent_result.intent}"
                
                logger.info("Performing rich semantic search: %s", full_search_text)

                rich_query_embedding = await self.embedding_service.generate_embedding(full_search_text)
                
                if user.last_latitude is not None and user.last_longitude is not None:
                    radius_m = settings.RECOMMENDATION_RADIUS_KM * 1000
                    recommended_products = await self.product_repo.search_semantic_near(
                        rich_query_embedding,
                        latitude=user.last_latitude,
                        longitude=user.last_longitude,
                        radius_m=radius_m,
                        pool_size=settings.RECOMMENDATION_POOL_SIZE,
                        final_limit=settings.RECOMMENDATION_FINAL_LIMIT,
                        threshold=settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD,
                        exclude_ids=exclude_ids,
                    )
                    # Fallback
                    if not recommended_products:
                        recommended_products = await self.product_repo.search_semantic(
                            rich_query_embedding,
                            pool_size=settings.RECOMMENDATION_POOL_SIZE,
                            final_limit=settings.RECOMMENDATION_FINAL_LIMIT,
                            threshold=settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD,
                            exclude_ids=exclude_ids,
                        )
                else:
                    recommended_products = await self.product_repo.search_semantic(
                        rich_query_embedding,
                        pool_size=settings.RECOMMENDATION_POOL_SIZE,
                        final_limit=settings.RECOMMENDATION_FINAL_LIMIT,
                        threshold=settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD,
                        exclude_ids=exclude_ids,
                    )

                if recommended_products:
                    logger.info("Found %d products, sending messages.", len(recommended_products))
                    new_ids = [p.id for p in recommended_products]
                    
                    for prod in recommended_products:
                        await self.messaging_service.send_product_message(msg.sender_id, prod)
                        # Optional: persist as outgoing message for generic history
                        await self.message_repo.create(message_models.MessageBase(
                            user_id=user.id,
                            type=message_models.MessageType.TEXT,
                            content=f"Recomendación: {prod.name}",
                            direction=message_models.MessageDirection.OUTGOING,
                            channel=msg.channel
                        ))

                    # ── Track results in session ───────────────────────────────
                    if current_session:
                        await self.recommendation_repo.add_product_ids(current_session.id, new_ids)
                    else:
                        current_session = await self.recommendation_repo.create(
                            user_id=user.id,
                            intent=intent_result.intent,
                            query=msg.text,
                            message_id=None,
                            product_ids=new_ids
                        )
                    
                    # ── Send Interactive "More" Button for Telegram ────────────
                    if msg.channel == message_models.MessageChannel.TELEGRAM:
                        # We send the button if we reached the limit (suggesting there might be more)
                        if len(recommended_products) >= settings.RECOMMENDATION_FINAL_LIMIT:
                            await self.messaging_service.send_options_message(
                                msg.sender_id,
                                "¿Te gustaría ver más opciones similares?",
                                options=[{"title": "🔍 Ver más opciones", "id": "more_recommendations"}]
                            )
                else:
                    logger.info("No relevant products found.")
                    if is_more_request:
                         await self.messaging_service.send_message(
                            msg.sender_id, 
                            "Ya no encontré más productos similares por ahora. ¿Buscas algo diferente?"
                        )

            # 7. Persist main outgoing message (AI greeting)
            if response_text:
                outgoing_message = message_models.MessageBase(
                    user_id=user.id,
                    type=message_models.MessageType.TEXT,
                    content=response_text,
                    direction=message_models.MessageDirection.OUTGOING,
                    channel=msg.channel,
                )
                await self.message_repo.create(outgoing_message)

        except Exception as e:
            logger.error("Error handling message: %s", e)
            logger.error("Stack trace: %s", "\n".join(logger.handlers[0].formatter.formatException(e) if logger.handlers else []))
            await self.messaging_service.send_message(
                msg.sender_id, "Lo siento, tuve un problema procesando tu mensaje. ¿Podrías intentar de nuevo?"
            )
        finally:
            # 8. Stop typing indicator
            await self.messaging_service.stop_typing_indicator(msg.sender_id, msg.external_message_id)
