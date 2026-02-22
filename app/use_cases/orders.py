import logging
from typing import Optional, List
from app.domain.models import user as user_models
from app.domain.models import order as order_models
from app.domain.models import product as product_models
from app.domain.models import intent as intent_models
from app.domain.ports import repositories

logger = logging.getLogger(__name__)

class OrderUseCases:
    def __init__(self, order_repo: repositories.OrderRepository):
        self.order_repo = order_repo

    async def handle_order_intent(
        self, 
        user: user_models.User, 
        intent_result: intent_models.IntentResult, 
        products: List[product_models.Product], 
        active_order: Optional[order_models.Order]
    ) -> str:
        """Handle logic for creating/updating orders."""
        entities_data = intent_result.entities
        target_product_name = entities_data.get("product_name") or entities_data.get("product")
        
        if not target_product_name:
             for p in products:
                 if p.name in str(entities_data):
                     target_product_name = p.name
                     break
        
        if not target_product_name:
            return "Entendí que quieres pedir algo, pero no identifiqué el producto. ¿Podrías decirme el nombre exacto del menú?"

        # Find product object
        product = next((p for p in products if p.name.lower() == target_product_name.lower()), None)
        
        if not product:
             return f"No encontré el producto '{target_product_name}'. Tenemos: {', '.join([p.name for p in products])}."

        quantity = int(entities_data.get("quantity", 1))
        
        if not active_order:
            active_order = await self.order_repo.create(order_models.OrderBase(
                user_id=user.id,
                status=order_models.OrderStatus.DRAFT,
                items=[],
                total=0.0
            ))
        
        existing_item = next((i for i in active_order.items if i["product_id"] == product.id), None)
        if existing_item:
            existing_item["quantity"] += quantity
        else:
            active_order.items.append({
                "product_id": product.id,
                "name": product.name,
                "price": product.price,
                "quantity": quantity
            })
            
        active_order.total = sum(item["price"] * item["quantity"] for item in active_order.items)
        await self.order_repo.update(active_order)
        
        return f"✅ Agregado: {quantity}x {product.name}. Total parcial: ${active_order.total}. ¿Algo más?"
