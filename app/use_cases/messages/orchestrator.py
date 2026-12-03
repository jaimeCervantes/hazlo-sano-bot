import logging
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.domain.models import message as message_models
from app.domain.models import user as user_models
from app.domain.ports import repositories, services

from .offer import CONFIRMATION_INTENT, OFFER_TTL, is_pending_offer
from .practices import PracticeAdvisor, compose_advice_message
from .response import MessageResponder
from .search import ProductSearcher, search_terms
from .session import SessionResolver

logger = logging.getLogger(__name__)

# El intent que sí pide un producto/artículo concreto, no un consejo.
_PRODUCT_INTENT = "Find product or service"

# Los cuatro pilares: piden consejo, no catálogo.
_PILLAR_INTENTS = [
    "Sleep and rest",
    "Natural and nutritious food",
    "Conscious movement and exercise",
    "Emotional and psychological health",
]

# Lo que se pregunta si el modelo marcó `needs_product_name` sin redactar la pregunta.
_ASK_PRODUCT_NAME = "¿Qué producto buscas? Dime su nombre o mándame una foto y te digo si lo tenemos."


def needs_product_name(intent_result: Any) -> bool:
    """Si el modelo dijo que la persona pide un producto sin nombrarlo.

    Tiene que ser exactamente `True`: el campo llega de un JSON generado y una cadena como "false"
    no puede bastar para dejar de buscar.
    """
    entities = getattr(intent_result, "entities", None)
    return isinstance(entities, dict) and entities.get("needs_product_name") is True


# El «sí» a la pregunta de cierre del consejo (`CONFIRMATION_INTENT`) y cuánto vive la oferta
# que lo espera (`OFFER_TTL`) viven en `offer.py`: `session.py` reconoce el mismo sí y tiene
# que medir la misma ventana, así que el valor no puede estar escrito en dos sitios.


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
            type=message_models.MessageType.IMAGE if msg.image_urls else message_models.MessageType.TEXT,
            content=msg.text or ("[imagen]" if msg.image_urls else ""),
            direction=message_models.MessageDirection.INCOMING,
            channel=msg.channel,
            metadata={"image_urls": msg.image_urls} if msg.image_urls else None,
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

            product_related_intents = [_PRODUCT_INTENT, *_PILLAR_INTENTS]

            is_relevant = bool(
                intent_result
                and (intent_result.intent in product_related_intents or is_more_request)
                and intent_result.confidence > 0.5
            )

            # `intent_result.seeks_product` es la señal explícita del LLM de que el mensaje pide
            # un producto concreto, independiente del pilar que le haya tocado — «quiero algo con
            # huevos» sigue siendo del pilar de alimentación, pero pide catálogo, no consejo. El
            # intent solo no bastaba: mensajes casi idénticos a los que sí acertaban con
            # `Find product or service` caían del lado del pilar.
            seeks_product = is_more_request or (
                is_relevant and (intent_result.intent == _PRODUCT_INTENT or intent_result.seeks_product)
            )

            # Los sustantivos concretos que el modelo propuso buscar («cortinas opacas, té
            # relajante») miden mucho mejor que el mensaje entero: una consulta de pilar
            # («Alimentación») queda a la misma distancia de todo el catálogo a la vez y el umbral
            # la corta. Si el modelo no propuso ninguno, se busca con el mensaje, como siempre.
            query = search_terms(intent_result.entities) if intent_result else None
            query = query or msg.text

            if needs_product_name(intent_result) and not is_more_request:
                # Pide un producto sin decir cuál («¿tiene disponible?») y ni la imagen ni la
                # conversación lo aclaran. Buscar con términos inventados mandaba productos al azar
                # (2026-10-29: Green Cleans a quien preguntaba por pan de muerto): se pregunta.
                await self.responder.send_message(msg, user, response_text or _ASK_PRODUCT_NAME)

            elif seeks_product:
                # Pide un producto/artículo concreto (o está paginando el catálogo): responde solo
                # con productos, sin consejo ni práctica de por medio. Anteponer eso a quien ya sabe
                # qué quiere es ruido, no ayuda.
                recommended_products, current_session = await self.searcher.search_and_update_session(
                    query=query,
                    intent_name=intent_result.intent,
                    user=user,
                    settings=settings,
                    exclude_ids=exclude_ids,
                    current_session=current_session,
                    is_more_request=is_more_request,
                )

                if len(recommended_products) > 0:
                    await self.responder.send_products(msg, user, recommended_products, settings)
                else:
                    await self.responder.send_fallback_no_products(msg, user, is_more_request)

            elif is_relevant:
                # Pide consejo de un pilar. Sus intenciones SON los cuatro pilares y 69 de sus 92
                # sesiones pidieron uno; en las 69 lo único que sabía hacer era buscar algo que
                # vender. Ahora el consejo y el estudio que lo sostiene van en un solo mensaje, y el
                # catálogo queda pendiente de que la persona diga que sí lo quiere — no se le impone
                # en el mismo turno.
                practice = None
                if self.practice_advisor:
                    practice = await self.practice_advisor.advise(query=msg.text, intent_name=intent_result.intent)

                await self.responder.send_message(msg, user, compose_advice_message(response_text, practice))
                await self.responder.send_advice_confirmation_button(msg)

                # Deja una marca de "consejo ofrecido, catálogo pendiente" para que, si la persona
                # contesta que sí, no tenga que repetir lo que ya escribió. Se guardan los términos
                # y no la pregunta humana: con los términos es con lo que hay que volver a buscar.
                # La pregunta no se pierde, vive en `messages`, que es su sitio.
                await self.searcher.open_offer(user=user, intent_name=intent_result.intent, query=query)

            elif intent_result and intent_result.intent == CONFIRMATION_INTENT:
                pending_offer = await self._pending_advice_offer(user.id)

                if pending_offer:
                    recommended_products, current_session = await self.searcher.search_and_update_session(
                        query=pending_offer.query,
                        intent_name=pending_offer.intent,
                        user=user,
                        settings=settings,
                        exclude_ids=[],
                        current_session=pending_offer,
                        is_more_request=False,
                    )

                    if len(recommended_products) > 0:
                        await self.responder.send_products(msg, user, recommended_products, settings)
                    else:
                        await self.responder.send_fallback_no_products(msg, user, is_more_request=False)
                else:
                    # El botón se resuelve sin LLM (ver session.py), así que aquí no siempre hay
                    # un response_text real que reenviar.
                    await self.responder.send_message(
                        msg,
                        user,
                        response_text or "No tengo un consejo pendiente para buscarte algo — cuéntame qué necesitas.",
                    )

            else:
                await self.responder.send_message(msg, user, response_text)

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

    async def _pending_advice_offer(self, user_id: str) -> Any | None:
        """La última oferta de consejo sin contestar, si sigue vigente.

        "Vigente" es: la última recomendación del usuario fue de un pilar (no de un producto ya
        buscado), nadie ha dicho todavía que sí, y no pasó la ventana de reutilización de sesión.
        Fuera de esa ventana, un "sí" suelto ya no se puede atribuir con confianza a ese consejo.

        Lo que decide es `accepted_at`, no si la sesión trae productos. Con el criterio viejo, una
        búsqueda aceptada que no encontró nada se quedaba sin productos y por tanto seguía
        contando como "pendiente": el siguiente "sí" repetía la misma búsqueda fallida. Y son
        justamente las consultas de pilar las que más a menudo vuelven vacías.
        """
        last_rec = await self.searcher.recommendation_repo.get_last_by_user(user_id)
        if not last_rec or last_rec.intent not in _PILLAR_INTENTS or not is_pending_offer(last_rec):
            return None

        created_at = getattr(last_rec, "created_at", None)
        if isinstance(created_at, datetime):
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            if (datetime.now(UTC) - created_at) >= OFFER_TTL:
                return None

        return last_rec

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
