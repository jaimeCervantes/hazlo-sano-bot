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

            # ── Build context for AI with Semantic Search ───────────────────
            active_order = await self.order_repo.get_active_order(user.id)
            
            # Generate embedding for the user's message to find relevant products/services
            query_embedding = await self.embedding_service.generate_embedding(msg.text)
            
            # Retrieve top 10 most relevant products/services
            products = await self.product_repo.search_semantic(query_embedding, limit=5)
            
            context = {
                "user": {"name": user.name, "external_id": user.external_id},
                "user_id": user.id,
                "active_order": active_order.model_dump() if active_order else None,
                "products": [p.model_dump() for p in products],
                "last_messages": [m.model_dump() for m in await self.message_repo.get_last_messages(user.id, 5)],
            }

            # ── Resolve intent ───────────────────────────────────────────────
            t0 = time.time()
            intent_result = await self.intent_resolver.resolve(saved_message.content, context)
            logger.info("Intent resolution took %.2fs", time.time() - t0)

            response_text = intent_result.response_text or "No entendí, ¿podrías repetir?"

            if intent_result.intent == "Order food":
                if intent_result.confidence < 0.7:
                    response_text = (
                        "No estoy seguro de qué quieres pedir. "
                        "¿Podrías ser más específico? (e.g. 'Quiero un Jugo Verde')"
                    )
                else:
                    response_text = await self.order_use_cases.handle_order_intent(
                        user, intent_result, products, active_order
                    )

            # ── Send main text reply ─────────────────────────────────────────
            await self.messaging_service.send_message(msg.sender_id, response_text)

            # ── Semantic Search & Rich Multimedia Follow-up ──────────────────
            # Always perform semantic search to see if the interaction relates to products/services.
            # Use intent, confidence, and AI response to find matching products.
            search_query = f"User intent: {intent_result.intent} (confidence: {intent_result.confidence}). AI Response: {response_text}"
            logger.info("Performing rich semantic search: %s", search_query)
            
            rich_query_embedding = await self.embedding_service.generate_embedding(search_query)
            
            # Threshold of 0.3 means we want a high cosine similarity (> 0.7)
            # Limit to top 2 results to avoid spamming the user
            recommended_products = await self.product_repo.search_semantic(rich_query_embedding, limit=2, threshold=0.3)

            # Check if intent is product/service related OR high confidence matches exist
            product_related_intents = [
                "Order food", "See menu", "Natural and nutritious food",
                "Conscious movement and exercise", "Emotional and psychological health"
            ]
            
            if recommended_products and (intent_result.intent in product_related_intents or intent_result.confidence > 0.6):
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
