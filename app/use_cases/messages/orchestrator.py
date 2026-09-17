import logging

from app.core.config import get_settings
from app.domain.models import message as message_models
from app.domain.models import user as user_models
from app.domain.ports import repositories, services

from .practices import PracticeAdvisor
from .response import MessageResponder
from .search import ProductSearcher, search_terms
from .session import SessionResolver

logger = logging.getLogger(__name__)

# Los cuatro pilares, tal como los nombra el resolutor de intenciones. Aquí el bot da consejo y
# **ofrece** buscar; no vuelca el catálogo.
PILLAR_INTENTS = (
    "Sleep and rest",
    "Natural and nutritious food",
    "Conscious movement and exercise",
    "Emotional and psychological health",
)

# La intención de quien ya pidió un producto con todas sus letras. A esa persona no se le vuelve a
# preguntar si quiere que busquemos: ya lo dijo.
CATALOGUE_INTENT = "Find product or service"

# Por debajo de esta confianza no se hace nada con la intención: ni se busca ni se ofrece.
_MIN_CONFIDENCE = 0.5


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
                is_offer_accept,
                response_text,
            ) = await self.session_resolver.resolve(msg=msg, user=user, settings=settings)

            # Ni al paginar el catálogo ni al aceptar la oferta hay consejo que dar: las dos son
            # respuestas a algo que el bot ya preguntó, no consultas nuevas.
            if not is_more_request and not is_offer_accept:
                await self.responder.send_message(msg, user, response_text)

            # Quien pidió catálogo —explícitamente, paginando o aceptando la oferta— recibe catálogo.
            wants_catalogue = (
                is_more_request or is_offer_accept or (intent_result and intent_result.intent == CATALOGUE_INTENT)
            )
            asked_about_pillar = intent_result and intent_result.intent in PILLAR_INTENTS

            if intent_result and intent_result.confidence > _MIN_CONFIDENCE and (wants_catalogue or asked_about_pillar):
                # Con qué texto se busca.
                #
                # «Alimentación» queda a 0.34-0.41 de TODOS los productos del catálogo, mientras que
                # un pedido concreto queda a 0.30: el umbral corta justo en medio de esa banda, y por
                # eso tres de cada cuatro búsquedas volvían vacías. El modelo sí sabe qué haría falta
                # —escribía «como cortinas opacas o tés relajantes» en su propia respuesta— y ahora
                # lo dice donde se puede usar. Con esos cuatro sustantivos la misma consulta encuentra
                # las sales de lavanda a 0.333.
                #
                # El mensaje NO se concatena: «No tiene más comida?» es una pregunta, y su vecino más
                # cercano en el catálogo era un libro con una pregunta en el título. El embedding
                # captura la forma, no solo el tema.
                query = search_terms(intent_result.entities) or msg.text

                if wants_catalogue:
                    # 6. Semantic Search
                    recommended_products, current_session = await self.searcher.search_and_update_session(
                        query=query,
                        intent_name=intent_result.intent,
                        user=user,
                        settings=settings,
                        exclude_ids=exclude_ids,
                        current_session=current_session,
                        is_more_request=is_more_request or is_offer_accept,
                    )

                    # 7. Response Sending
                    if len(recommended_products) > 0:
                        await self.responder.send_products(msg, user, recommended_products, settings)
                    else:
                        await self.responder.send_fallback_no_products(msg, is_more_request)
                else:
                    # 6'. Práctica primero, oferta después.
                    #
                    # Sus intenciones SON los cuatro pilares y 69 de sus 92 sesiones pidieron uno; en
                    # las 69 lo único que sabía hacer era buscar algo que vender. Ahora primero se
                    # ofrece qué hacer —con su ancla y el estudio que lo sostiene— y después se
                    # **pregunta** si además busca qué hay cerca para hacerlo. Lo segundo ya no se
                    # da por hecho: la mitad comercial de la respuesta ahora se pide.
                    if self.practice_advisor:
                        practice = await self.practice_advisor.advise(query=msg.text, intent_name=intent_result.intent)
                        if practice:
                            await self.responder.send_practice(msg, user, practice)

                    # 7'. La oferta se guarda antes de enviarse: si el envío falla, lo que queda es
                    # una oferta que nadie vio, y no un sí que no encuentra qué buscar.
                    #
                    # Se guardan los términos y no la pregunta porque `query` es con lo que hay que
                    # volver a buscar cuando la persona diga que sí, minutos después. La pregunta
                    # humana no se pierde: vive en `messages`, que es su sitio.
                    await self.searcher.open_offer(user=user, intent_name=intent_result.intent, query=query)
                    await self.responder.send_catalog_offer(msg, user, has_location=user.last_latitude is not None)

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
