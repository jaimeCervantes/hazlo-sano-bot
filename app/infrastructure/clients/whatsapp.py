import contextlib
import logging
import traceback

import httpx

from app.core.config import get_settings
from app.domain.models.product_caption import fit_caption
from app.domain.models.product_url import get_formatted_product_url, resolve_image_url
from app.domain.ports.services import WhatsAppService

logger = logging.getLogger(__name__)


class WhatsAppClient(WhatsAppService):
    def __init__(self, api_token: str, phone_number_id: str):
        self.api_url = f"https://graph.facebook.com/v24.0/{phone_number_id}/messages"
        self.headers = {
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        }

    async def send_message(self, to: str, content: str) -> bool:
        data = {
            "messaging_product": "whatsapp",
            "to": self.format_whatsapp_number(to),
            "type": "text",
            "text": {"body": content},
        }

        logger.debug("Sending message to %s with payload: %s", to, data)

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(self.api_url, headers=self.headers, json=data)
                logger.debug("WhatsApp API response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending WhatsApp message to %s: %s", to, e)
                with contextlib.suppress(BaseException):
                    logger.error("Response body: %s", response.text)
                logger.error(traceback.format_exc())
                return False

    async def start_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        if not message_id:
            logger.warning("WhatsApp start_typing_indicator requires a message_id to mark as read.")
            return

        data = {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": message_id,
            "typing_indicator": {"type": "text"},
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(self.api_url, headers=self.headers, json=data)
                logger.debug("WhatsApp API typing indicator response [%s]: %s", response.status_code, response.text)
            except httpx.HTTPError as e:
                logger.error("Error sending WhatsApp typing indicator: %s", e)

    async def stop_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        """No-op for WhatsApp as it doesn't have a specific 'stop typing' action."""
        pass

    async def send_product_message(self, to: str, product) -> bool:
        """Sends a rich multimedia message (image + caption) with product details."""
        settings = get_settings()

        # El pie de foto cabe en los 1024 que acepta WhatsApp, y lo que cede espacio es la
        # descripción. Antes se recortaba con `caption[:1024]` al final, o sea DESPUÉS de pegar el
        # enlace de compra: en las fichas con descripción larga el enlace era lo primero que se
        # perdía, que es justo lo contrario de lo que interesa conservar.
        tail = f"*Precio: ${product.price:.2f}*\n"
        if product.product_url:
            formatted_url = get_formatted_product_url(product.product_url, settings.PRODUCT_URL_MESSAGE)
            tail += f"\n👉 *Más detalles / Comprar:* {formatted_url}\n"
        else:
            tail += "\n"

        caption = fit_caption(
            head=f"Según lo que buscas, estas opción podría gustarte:\n*{product.name}*\n",
            description=f"{product.description}\n" if product.description else "",
            tail=tail,
        )

        # WhatsApp requires a valid URL. Fallback order: Product Image -> Seller Logo -> Placeholder
        image_url = resolve_image_url(
            product.image_url,
            product.seller.logo_url if product.seller else None,
            fallback=settings.DEFAULT_PRODUCT_IMAGE_URL,
        )

        data = {
            "messaging_product": "whatsapp",
            "to": self.format_whatsapp_number(to),
            "type": "image",
            "image": {"link": image_url, "caption": caption},
        }

        logger.debug("Sending product message to %s with payload: %s", to, data)

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(self.api_url, headers=self.headers, json=data)
                logger.debug("WhatsApp API product message response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending WhatsApp product message to %s: %s", to, e)
                with contextlib.suppress(BaseException):
                    logger.error("Response body: %s", response.text)
                logger.error(traceback.format_exc())

        # Última red: la recomendación vale más que su foto. Si la imagen no se pudo enviar, el
        # producto igual llega como texto en vez de perderse en silencio.
        logger.warning("Falling back to text for product %s", product.name)
        return await self.send_message(
            to, f"{product.name}\nPrecio: ${product.price:.2f}\n{product.product_url or ''}"
        )

    async def send_options_message(self, to: str, text: str, options: list[dict[str, str]]) -> bool:
        """Fallback for WhatsApp: sends as plain text list for now."""
        content = text + "\n\n" + "\n".join([f"• {opt['title']}" for opt in options])
        return await self.send_message(to, content)

    def format_whatsapp_number(self, phone: str) -> str:
        cleaned = "".join(filter(str.isdigit, phone))
        if cleaned.startswith("521") and len(cleaned) == 13:
            cleaned = "52" + cleaned[3:]
        elif cleaned.startswith("549") and len(cleaned) == 13:
            cleaned = "54" + cleaned[3:]
        return cleaned
