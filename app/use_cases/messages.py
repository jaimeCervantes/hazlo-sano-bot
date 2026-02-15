import logging
import json
from typing import Optional

from app.domain import interfaces, entities

logger = logging.getLogger(__name__)


class MessageUseCases:
    def __init__(
        self,
        message_repo: interfaces.MessageRepository,
        user_repo: interfaces.UserRepository,
        whatsapp_service: interfaces.WhatsAppService,
        intent_resolver: interfaces.IntentResolver,
        product_repo: interfaces.ProductRepository,
        order_repo: interfaces.OrderRepository,
    ):
        self.message_repo = message_repo
        self.user_repo = user_repo
        self.whatsapp_service = whatsapp_service
        self.intent_resolver = intent_resolver
        self.product_repo = product_repo
        self.order_repo = order_repo

    async def process_incoming_message(self, data: dict):
        """Process an incoming WhatsApp webhook payload."""
        try:
            entry = data["entry"][0]
            changes = entry["changes"][0]
            value = changes["value"]

            # Guard: ignore status events (delivery receipts, read receipts, etc.)
            if "messages" not in value:
                logger.debug("Ignoring non-message event (e.g. status update)")
                return

            message_data = value["messages"][0]
            wam_id = message_data["id"]
            contact = value["contacts"][0]

            # Guard: deduplication
            existing_message = await self.message_repo.get_by_whatsapp_id(wam_id)
            if existing_message:
                logger.info("Ignoring duplicate message (whatsapp_id=%s)", wam_id)
                return

            phone_number = contact["wa_id"]
            name = contact["profile"]["name"]

            # 1. Get or Create User
            user = await self.user_repo.get_by_phone(phone_number)
            if not user:
                user = await self.user_repo.create(
                    entities.UserBase(phone_number=phone_number, name=name)
                )

            # 2. Save Incoming Message
            incoming_message = entities.MessageBase(
                user_id=user.id,
                type=entities.MessageType.TEXT,
                content=message_data["text"]["body"],
                direction=entities.MessageDirection.INCOMING,
                whatsapp_id=wam_id,
            )
            saved_message = await self.message_repo.create(incoming_message)

            # 3. Gather Context for AI
            active_order = await self.order_repo.get_active_order(user.id)
            products = await self.product_repo.get_all()
            
            context = {
                "user": {"name": user.name, "phone": user.phone_number},
                "active_order": active_order.model_dump() if active_order else None,
                "products": [p.model_dump() for p in products],
                "last_messages": [m.model_dump() for m in await self.message_repo.get_last_messages(user.id, 5)]
            }

            logger.info(f"Context: {context['last_messages']}")

            # 4. Resolve Intent
            import time
            t0 = time.time()
            intent_result = await self.intent_resolver.resolve(saved_message.content, context)
            logger.info(f"Intent resolution took {time.time() - t0:.2f}s")
            
            response_text = intent_result.response_text or "No entendí, ¿podrías repetir?"

            # 5. Handle Intent Actions
            if intent_result.intent == "pedido_comida":
                if intent_result.confidence < 0.7:
                     response_text = "No estoy seguro de qué quieres pedir. ¿Podrías ser más específico? (e.g. 'Quiero un Jugo Verde')"
                else:
                    response_text = await self._handle_order_intent(user, intent_result, products, active_order)

            # 6. Send Response
            await self.whatsapp_service.send_message(user.phone_number, response_text)

            # 7. Save Outgoing Message
            outgoing_message = entities.MessageBase(
                user_id=user.id,
                type=entities.MessageType.TEXT,
                content=response_text,
                direction=entities.MessageDirection.OUTGOING,
            )
            await self.message_repo.create(outgoing_message)

        except KeyError as e:
            logger.error("Error parsing webhook data — missing key: %s", e)
        except Exception as e:
            logger.exception("Unexpected error processing message: %s", e)

    async def _handle_order_intent(
        self, 
        user: entities.User, 
        intent_result: entities.IntentResult, 
        products: list[entities.Product], 
        active_order: Optional[entities.Order]
    ) -> str:
        """Handle logic for creating/updating orders."""
        
        entities_data = intent_result.entities
        # Expecting 'product_name' or similar from AI. The prompt instructions said:
        # "entities: Dictionary of extracted entities (e.g., product_name, quantity). Use product names from the list."
        
        # This is where fuzzy matching or strict ID matching from AI helps.
        # Assuming AI returns product NAME exactly as in the list because of the prompt instructions.
        
        target_product_name = entities_data.get("product_name") or entities_data.get("product")
        if not target_product_name:
             # Try to find if any product name is in the entities_data values
             for p in products:
                 if p.name in str(entities_data): # naive check
                     target_product_name = p.name
                     break
        
        if not target_product_name:
            return "Entendí que quieres pedir algo, pero no identifiqué el producto. ¿Podrías decirme el nombre exacto del menú?"

        # Find product object
        product = next((p for p in products if p.name.lower() == target_product_name.lower()), None)
        
        if not product:
             return f"No encontré el producto '{target_product_name}'. Tenemos: {', '.join([p.name for p in products])}."

        quantity = int(entities_data.get("quantity", 1))
        
        # Update or Create Order
        if not active_order:
            active_order = await self.order_repo.create(entities.OrderBase(
                user_id=user.id,
                status=entities.OrderStatus.DRAFT,
                items=[],
                total=0.0
            ))
        
        # Add item to order items
        # items is a list of dicts
        new_item = {
            "product_id": product.id,
            "name": product.name,
            "price": product.price,
            "quantity": quantity
        }
        
        # Simple logic: append. complex logic: consolidate same items.
        # Check if item exists
        existing_item = next((i for i in active_order.items if i["product_id"] == product.id), None)
        if existing_item:
            existing_item["quantity"] += quantity
        else:
            active_order.items.append(new_item)
            
        # Recalculate total
        active_order.total = sum(item["price"] * item["quantity"] for item in active_order.items)
        
        # Save
        await self.order_repo.update(active_order)
        
        return f"✅ Agregado: {quantity}x {product.name}. Total parcial: ${active_order.total}. ¿Algo más?"
