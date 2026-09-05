import logging

from app.core.config import get_settings
from app.domain.models import message as message_models
from app.domain.models import user as user_models
from app.domain.ports import repositories, services

from .practices import PracticeAdvisor
from .response import MessageResponder
from .search import ProductSearcher
from .session import SessionResolver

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
        practice_repo: repositories.PracticeRepository | None = None,
    ):
        self.message_repo = message_repo
        self.user_repo = user_repo

        # Instantiate sub-components
        self.session_resolver = SessionResolver(
            recommendation_repo=recommendation_repo, intent_resolver=intent_resolver, message_repo=message_repo
        )
        self.searcher = ProductSearcher(
            product_repo=product_repo, embedding_service=embedding_service, recommendation_repo=recommendation_repo
        )
        self.responder = MessageResponder(messaging_service=messaging_service, message_repo=message_repo)
        # Opcional a propósito: si el catálogo de prácticas no está disponible, el bot sigue
        # contestando exactamente como antes. Que falte el consejo degrada la respuesta, no la
        # tumba, y así este cambio no puede dejar sin servicio a los 484 mensajes que ya funcionan.
        self.practice_advisor = (
            PracticeAdvisor(practice_repo=practice_repo, embedding_service=embedding_service) if practice_repo else None
        )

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
            user = await self.user_repo.create(user_models.UserBase(external_id=msg.sender_id, name=msg.sender_name))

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
                await self.responder.messaging_service.send_message(
                    msg.sender_id, "📍 Ubicación recibida. ¿En qué producto puedo ayudarte?"
                )
                return

        # 4. Show typing indicator
        await self.responder.start_typing(msg)

        settings = get_settings()
        try:
            # 5. Session & Intent Resolution
            (
                current_session,
                exclude_ids,
                intent_result,
                is_more_request,
                response_text,
            ) = await self.session_resolver.resolve(msg=msg, user=user, settings=settings)

            if not is_more_request:
                await self.responder.send_message(msg, user, response_text)

            product_related_intents = [
                "Find product or service",
                "Sleep and rest",
                "Natural and nutritious food",
                "Conscious movement and exercise",
                "Emotional and psychological health",
            ]

            if (
                intent_result
                and (intent_result.intent in product_related_intents or is_more_request)
                and intent_result.confidence > 0.5
            ):
                # 5.5 Practice first, catalogue second.
                #
                # Sus intenciones SON los cuatro pilares y 69 de sus 92 sesiones pidieron uno; en las
                # 69 lo único que sabía hacer era buscar algo que vender. Ahora primero se ofrece qué
                # hacer —con su ancla y el estudio que lo sostiene— y después lo que hay cerca para
                # hacerlo. Es la composición que el sitio ya hace en la sección local de cada pilar.
                #
                # No se ofrece al pedir «más opciones»: ahí la persona está paginando el catálogo y
                # repetirle el consejo sería ruido.
                if self.practice_advisor and not is_more_request:
                    practice = await self.practice_advisor.advise(query=msg.text, intent_name=intent_result.intent)
                    if practice:
                        await self.responder.send_practice(msg, user, practice)

                # 6. Semantic Search
                recommended_products, current_session = await self.searcher.search_and_update_session(
                    query=msg.text,
                    intent_name=intent_result.intent,
                    user=user,
                    settings=settings,
                    exclude_ids=exclude_ids,
                    current_session=current_session,
                    is_more_request=is_more_request,
                )

                # 7. Response Sending
                if len(recommended_products) > 0:
                    await self.responder.send_products(msg, user, recommended_products, settings)
                else:
                    await self.responder.send_fallback_no_products(msg, is_more_request)

        except Exception as e:
            logger.error("Error handling message: %s", e)
            logger.error(
                "Stack trace: %s", "\n".join(logger.handlers[0].formatter.formatException(e) if logger.handlers else [])
            )
            await self.responder.messaging_service.send_message(
                msg.sender_id, "Lo siento, tuve un problema procesando tu mensaje. ¿Podrías intentar de nuevo?"
            )
        finally:
            # 8. Stop typing indicator
            await self.responder.stop_typing(msg)

    async def handle_inline_query(self, msg: message_models.IncomingMessage) -> None:
        """Handles an inline query request from Telegram."""
        if not msg.is_inline_query or not msg.inline_query_id:
            return

        try:
            settings = get_settings()
            logger.info("Handling inline query: '%s'", msg.text)

            # Use fast text search
            products = await self.searcher.product_repo.search_by_text(msg.text, limit=10)

            # Delegate presentation to the infrastructure layer
            await self.responder.messaging_service.answer_inline_query(msg.inline_query_id, products, settings)

        except Exception as e:
            logger.error("Error handling inline query: %s", e)
