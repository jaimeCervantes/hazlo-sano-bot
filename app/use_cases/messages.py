import logging
from app.domain.ports import repositories, services
from app.domain.models import user as user_models
from app.domain.models import message as message_models
from app.domain.models import order as order_models
from app.domain.models import product as product_models
from app.domain.models import intent as intent_models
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
    ):
        self.message_repo = message_repo
        self.user_repo = user_repo
        self.messaging_service = messaging_service
        self.intent_resolver = intent_resolver
        self.product_repo = product_repo
        self.order_repo = order_repo
        self.order_use_cases = OrderUseCases(order_repo)

    async def process_incoming_message(self, data: dict):
        """Process an incoming WhatsApp webhook payload."""
        try:
            entry = data["entry"][0]
            changes = entry["changes"][0]
            value = changes["value"]

            if "messages" not in value:
                logger.debug("Ignoring non-message event (e.g. status update)")
                return

            message_data = value["messages"][0]
            wam_id = message_data["id"]
            contact = value["contacts"][0]

            existing_message = await self.message_repo.get_by_whatsapp_id(wam_id)
            if existing_message:
                logger.info("Ignoring duplicate message (whatsapp_id=%s)", wam_id)
                return

            phone_number = contact["wa_id"]
            name = contact["profile"]["name"]

            user = await self.user_repo.get_by_phone(phone_number)
            if not user:
                user = await self.user_repo.create(
                    user_models.UserBase(phone_number=phone_number, name=name)
                )

            incoming_message = message_models.MessageBase(
                user_id=user.id,
                type=message_models.MessageType.TEXT,
                content=message_data["text"]["body"],
                direction=message_models.MessageDirection.INCOMING,
                whatsapp_id=wam_id,
            )
            saved_message = await self.message_repo.create(incoming_message)

            active_order = await self.order_repo.get_active_order(user.id)
            products = await self.product_repo.get_all()
            
            context = {
                "user": {"name": user.name, "phone": user.phone_number },
                "user_id": user.id,
                "active_order": active_order.model_dump() if active_order else None,
                "products": [p.model_dump() for p in products],
                "last_messages": [m.model_dump() for m in await self.message_repo.get_last_messages(user.id, 5)]
            }

            import time
            t0 = time.time()
            intent_result = await self.intent_resolver.resolve(saved_message.content, context)
            logger.info(f"Intent resolution took {time.time() - t0:.2f}s")
            
            response_text = intent_result.response_text or "No entendí, ¿podrías repetir?"

            if intent_result.intent == "pedido_comida":
                if intent_result.confidence < 0.7:
                     response_text = "No estoy seguro de qué quieres pedir. ¿Podrías ser más específico? (e.g. 'Quiero un Jugo Verde')"
                else:
                    response_text = await self.order_use_cases.handle_order_intent(user, intent_result, products, active_order)

            await self.messaging_service.send_message(user.phone_number, response_text)

            outgoing_message = message_models.MessageBase(
                user_id=user.id,
                type=message_models.MessageType.TEXT,
                content=response_text,
                direction=message_models.MessageDirection.OUTGOING,
            )
            await self.message_repo.create(outgoing_message)

        except KeyError as e:
            logger.error("Error parsing webhook data — missing key: %s", e)
        except Exception as e:
            logger.exception("Unexpected error processing message: %s", e)
