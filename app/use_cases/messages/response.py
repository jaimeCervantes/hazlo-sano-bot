import logging
from typing import Any

from app.domain.models import message as message_models
from app.domain.models.practice import Practice
from app.domain.ports import repositories, services

from .offer import OFFER_BUTTON_TITLE, OFFER_CALLBACK, build_offer_text
from .practices import format_practice

logger = logging.getLogger(__name__)


class MessageResponder:
    def __init__(
        self,
        messaging_service: services.MessagingService,
        message_repo: repositories.MessageRepository,
    ):
        self.messaging_service = messaging_service
        self.message_repo = message_repo

    async def send_message(self, msg: message_models.IncomingMessage, user: Any, response_text: str | None) -> None:
        if response_text:
            await self.messaging_service.send_message(msg.sender_id, response_text)

            outgoing_message = message_models.MessageBase(
                user_id=user.id,
                type=message_models.MessageType.TEXT,
                content=response_text,
                direction=message_models.MessageDirection.OUTGOING,
                channel=msg.channel,
            )
            await self.message_repo.create(outgoing_message)

    async def send_practice(self, msg: message_models.IncomingMessage, user: Any, practice: Practice) -> None:
        """Envía la práctica antes que los productos, y la deja registrada como cualquier respuesta.

        Se guarda con su clave y no con su texto entero: el mensaje se reconstruye del catálogo, y
        lo que interesa saber después es qué se recomendó, no cómo estaba redactado ese día.
        """
        await self.messaging_service.send_message(msg.sender_id, format_practice(practice))
        await self.message_repo.create(
            message_models.MessageBase(
                user_id=user.id,
                type=message_models.MessageType.TEXT,
                content=f"Práctica: {practice.key}",
                direction=message_models.MessageDirection.OUTGOING,
                channel=msg.channel,
            )
        )

    async def send_catalog_offer(self, msg: message_models.IncomingMessage, user: Any, has_location: bool) -> None:
        """Pregunta si buscamos, en vez de mandar el catálogo sin que nadie lo pida.

        En Telegram va con botón, que es lo que ya hace «ver más opciones» y lo que convierte la
        respuesta en un toque. En WhatsApp y Facebook `send_options_message` degrada a una viñeta de
        texto que no aporta nada al lado de la instrucción de responder, así que ahí va el mensaje
        limpio.

        Se guarda como cualquier respuesta: es la conversación, y sin ella el modelo no entendería
        el «sí» que viene después.
        """
        text = build_offer_text(has_location=has_location)

        if msg.channel == message_models.MessageChannel.TELEGRAM:
            await self.messaging_service.send_options_message(
                msg.sender_id, text, options=[{"title": OFFER_BUTTON_TITLE, "id": OFFER_CALLBACK}]
            )
        else:
            await self.messaging_service.send_message(msg.sender_id, text)

        await self.message_repo.create(
            message_models.MessageBase(
                user_id=user.id,
                type=message_models.MessageType.TEXT,
                content=text,
                direction=message_models.MessageDirection.OUTGOING,
                channel=msg.channel,
            )
        )

    async def send_products(
        self, msg: message_models.IncomingMessage, user: Any, recommended_products: list[Any], settings: Any
    ) -> None:
        if len(recommended_products) > 0:
            logger.info("Found %d products, sending messages.", len(recommended_products))
            for prod in recommended_products:
                await self.messaging_service.send_product_message(msg.sender_id, prod)

                await self.message_repo.create(
                    message_models.MessageBase(
                        user_id=user.id,
                        type=message_models.MessageType.TEXT,
                        content=f"Recomendación: {prod.name}",
                        direction=message_models.MessageDirection.OUTGOING,
                        channel=msg.channel,
                    )
                )

            if (
                msg.channel == message_models.MessageChannel.TELEGRAM
                and len(recommended_products) >= settings.RECOMMENDATION_FINAL_LIMIT
            ):
                await self.messaging_service.send_options_message(
                    msg.sender_id,
                    "¿Te gustaría ver más opciones similares?",
                    options=[{"title": "🔍 Ver más opciones", "id": "more_recommendations"}],
                )

    async def send_fallback_no_products(self, msg: message_models.IncomingMessage, is_more_request: bool) -> None:
        logger.info("No relevant products found.")
        if is_more_request:
            await self.messaging_service.send_message(
                msg.sender_id, "Ya no encontré más productos similares por ahora. ¿Buscas algo diferente?"
            )
        else:
            await self.messaging_service.send_message(
                msg.sender_id,
                "No encontré productos o servicios cercanos que coincidan con lo que necesitas.",
            )

    async def start_typing(self, msg: message_models.IncomingMessage) -> None:
        await self.messaging_service.start_typing_indicator(msg.sender_id, msg.external_message_id)

    async def stop_typing(self, msg: message_models.IncomingMessage) -> None:
        await self.messaging_service.stop_typing_indicator(msg.sender_id, msg.external_message_id)
