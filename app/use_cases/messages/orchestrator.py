import logging

from app.core.config import get_settings
from app.domain.models import message as message_models
from app.domain.models import user as user_models
from app.domain.ports import repositories, services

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
                if recommended_products:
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
            logger.info("Handling inline query: '%s'", msg.text)

            # Use fast text search
            products = await self.searcher.product_repo.search_by_text(msg.text, limit=10)

            results = []
            for p in products:
                # Telegram requires unique string ID for each result
                result_id = str(p.id)
                image_url = (
                    p.image_url
                    or "https://hazlosano-telegram-catalogo-962754935342.northamerica-south1.run.app/logo.webp"
                )

                # Format price safely
                safe_price = f"${p.price:.2f}"
                description = f"Precio: {safe_price} | {p.description or ''}"
                if len(description) > 100:
                    description = description[:97] + "..."

                # Format the message that will be sent to the chat
                # It must match Telegram's parse_mode (MarkdownV2 was used inside TelegramClient)
                # But here we pass it as raw text and TelegramClient isn't intercepting the message contents for inline query
                # Actually, the "InputTextMessageContent" allows parse_mode:

                # We do simple manual escaping for the markdown text
                def escape_md(t: str) -> str:
                    for char in r"_*[]()~`>#+-=|{}.!":
                        t = t.replace(char, f"\\{char}")
                    return t

                msg_text = (
                    f"*{escape_md(p.name)}*\nPrecio: *{escape_md(safe_price)}*\n\n{escape_md(p.description or '')}"
                )

                product_url = p.product_url or "https://hazlosano.com/"

                result = {
                    "type": "article",
                    "id": result_id,
                    "title": p.name,
                    "description": description,
                    "thumbnail_url": image_url,
                    "input_message_content": {
                        "message_text": msg_text,
                        "parse_mode": "MarkdownV2",
                        "link_preview_options": {"url": image_url, "prefer_large_media": True, "show_above_text": True},
                    },
                    "reply_markup": {"inline_keyboard": [[{"text": "🛒 Ver detalles / Comprar", "url": product_url}]]},
                }

                # If there's an image, consider setting photo option or keep it as an article with thumbnail
                results.append(result)

            # Answer query
            if hasattr(self.responder.messaging_service, "answer_inline_query"):
                await self.responder.messaging_service.answer_inline_query(msg.inline_query_id, results)
            else:
                logger.warning("messaging_service does not support answer_inline_query")

        except Exception as e:
            logger.error("Error handling inline query: %s", e)
