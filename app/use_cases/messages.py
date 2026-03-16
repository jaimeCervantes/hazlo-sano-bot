import logging
import time
from app.domain.ports import repositories, services
from app.domain.models import user as user_models
from app.domain.models import message as message_models
from app.domain.models import order as order_models
from app.domain.models import product as product_models
from app.domain.models import intent as intent_models
from app.domain.models.message import IncomingMessage
from app.use_cases.orders import OrderUseCases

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
    ):
        self.message_repo = message_repo
        self.user_repo = user_repo
        self.messaging_service = messaging_service
        self.intent_resolver = intent_resolver
        self.product_repo = product_repo
        self.order_repo = order_repo
        self.embedding_service = embedding_service
        self.order_use_cases = OrderUseCases(order_repo)

    async def handle(self, msg: IncomingMessage) -> None:
        """Process a channel-agnostic IncomingMessage."""
        try:
            await self.messaging_service.start_typing_indicator(msg.sender_id, msg.external_message_id)

            # ── Deduplication ────────────────────────────────────────────────
            existing = await self.message_repo.get_by_external_message_id(msg.external_message_id)
            if existing:
                logger.info("Ignoring duplicate message (external_id=%s)", msg.external_message_id)
                return

            # ── Upsert user ──────────────────────────────────────────────────
            user = await self.user_repo.get_by_external_id(msg.sender_id)
            if not user:
                user = await self.user_repo.create(
                    user_models.UserBase(external_id=msg.sender_id, name=msg.sender_name)
                )

            # ── Persist incoming message ─────────────────────────────────────
            incoming_message = message_models.MessageBase(
                user_id=user.id,
                type=message_models.MessageType.TEXT,
                content=msg.text,
                direction=message_models.MessageDirection.INCOMING,
                channel=msg.channel,
                external_message_id=msg.external_message_id,
            )
            saved_message = await self.message_repo.create(incoming_message)

            # ── Location message → save coords & confirm ─────────────────────
            if msg.latitude is not None and msg.longitude is not None:
                user = await self.user_repo.update_location(user.id, msg.latitude, msg.longitude)
                logger.info("Updated location for user %s: (%s, %s)", user.id, msg.latitude, msg.longitude)
                await self.messaging_service.send_message(
                    msg.sender_id,
                    "📍 ¡Ubicación recibida! Ahora te recomendaré productos y servicios cercanos a ti.",
                )
                # Persist outgoing confirmation
                outgoing = message_models.MessageBase(
                    user_id=user.id,
                    type=message_models.MessageType.TEXT,
                    content="📍 ¡Ubicación recibida! Ahora te recomendaré productos y servicios cercanos a ti.",
                    direction=message_models.MessageDirection.OUTGOING,
                    channel=msg.channel,
                )
                await self.message_repo.create(outgoing)
                return

            last_messages = await self.message_repo.get_last_messages(user.id, 5)

            context = {
                "user": {"name": user.name, "external_id": user.external_id},
                "user_id": user.id,
                "has_location": user.last_latitude is not None,
                "is_first_message": len(last_messages) == 0,
                "last_messages": [m.model_dump() for m in last_messages],
            }

            # ── Resolve intent ───────────────────────────────────────────────
            t0 = time.time()
            intent_result = await self.intent_resolver.resolve(saved_message.content, context)
            logger.info(f"Intent resolution for intent {intent_result.intent} took {time.time() - t0}s")

            response_text = intent_result.response_text or "No entendí, ¿podrías repetir?"

            if intent_result.intent == "Order food":
                if intent_result.confidence < 0.7:
                    response_text = (
                        "No estoy seguro de qué quieres pedir. "
                        "¿Podrías ser más específico? (e.g. 'Quiero un Jugo Verde')"
                    )

            # ── Send main text reply ─────────────────────────────────────────
            await self.messaging_service.send_message(msg.sender_id, response_text)
            
            # Check if intent is product/service related OR high confidence matches exist
            product_related_intents = [
                "Find product or service", "Sleep and rest", "Natural and nutritious food",
                "Conscious movement and exercise", "Emotional and psychological health"
            ]
        
            if len(last_messages) > 1 and intent_result.intent in product_related_intents and intent_result.confidence > 0.5:
                # ── Semantic Search & Rich Multimedia Follow-up ──────────────────
                # Always perform semantic search to see if the interaction relates to products/services.
                # Use intent, confidence, and AI response to find matching products.
                search_query = f"User message: {msg.text}. User intent: {intent_result.intent} (confidence: {intent_result.confidence})."
                logger.info("Performing rich semantic search: %s", search_query)

                rich_query_embedding = await self.embedding_service.generate_embedding(search_query)
                from app.core.config import get_settings
                settings = get_settings()
                threshold = settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD
                # Threshold of 0.3 means we want a high cosine similarity (> 0.7), we are using 0.4 to be a bit more flexible in matching products/services that may not be an exact match but still relevant to the user's intent and the AI's response.
                # Limit to top 3 results to avoid spamming the user
                if user.last_latitude is not None and user.last_longitude is not None:
                    radius_m = settings.RECOMMENDATION_RADIUS_KM * 1000
                    logger.info("Using geo-filtered search (radius=%dm) for user %s", radius_m, user.id)
                    recommended_products = await self.product_repo.search_semantic_near(
                        rich_query_embedding,
                        latitude=user.last_latitude,
                        longitude=user.last_longitude,
                        radius_m=radius_m,
                        limit=3,
                        threshold=threshold
                    )
                    # Fallback: if no nearby products, try global search
                    if not recommended_products:
                        logger.info("No nearby products found, falling back to global semantic search.")
                        recommended_products = await self.product_repo.search_semantic(rich_query_embedding, limit=3, threshold=threshold)
                else:
                    recommended_products = await self.product_repo.search_semantic(rich_query_embedding, limit=3, threshold=threshold)

                if recommended_products and len(recommended_products) > 0:
                    logger.info("Found %d relevant products within threshold, sending rich media messages.", len(recommended_products))
                    for prod in recommended_products:
                        await self.messaging_service.send_product_message(msg.sender_id, prod)
                else:
                    logger.info("No relevant products found within the threshold limit.")

            # ── Persist outgoing message ─────────────────────────────────────
            outgoing_message = message_models.MessageBase(
                user_id=user.id,
                type=message_models.MessageType.TEXT,
                content=response_text,
                direction=message_models.MessageDirection.OUTGOING,
                channel=msg.channel,
            )
            await self.message_repo.create(outgoing_message)

        except Exception as e:
            logger.exception("Unexpected error processing message: %s", e)
        finally:
            await self.messaging_service.stop_typing_indicator(msg.sender_id, msg.external_message_id)
