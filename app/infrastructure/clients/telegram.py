"""Telegram client for sending messages.
"""
import logging
import httpx
import traceback
from typing import Any, Optional
from app.domain.ports.services import MessagingService

logger = logging.getLogger(__name__)

class TelegramClient(MessagingService):
    def __init__(self, bot_token: str):
        self.api_url = f"https://api.telegram.org/bot{bot_token}"
        self.headers = {
            "Content-Type": "application/json",
        }

    def _escape_markdown_v2(self, text: str) -> str:
        """Escapes special characters for Telegram MarkdownV2.
        
        Reserved characters are: _ * [ ] ( ) ~ ` > # + - = | { } . !
        """
        if not text:
            return ""
        special_chars = r"_*[]()~`>#+-=|{}.!"
        escaped = text
        for char in special_chars:
            escaped = escaped.replace(char, f"\\{char}")
        return escaped

    async def send_message(self, to: str, content: str) -> bool:
        data = {
            "chat_id": to,
            "text": content,
            "parse_mode": "MarkdownV2",
        }

        logger.debug("Sending Telegram message to %s with payload: %s", to, data)

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.api_url}/sendMessage", json=data)
                logger.debug("Telegram API response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram message to %s: %s", to, e)
                try:
                    logger.error("Response body: %s", response.text)
                except Exception:
                    pass
                logger.error(traceback.format_exc())
                return False

    async def send_typing_indicator(self, to: str, message_id: Optional[str] = None) -> bool:
        data = {
            "chat_id": to,
            "action": "typing"
        }
     
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.api_url}/sendChatAction", json=data)
                logger.debug("Telegram API typing indicator response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram typing indicator: %s", e)
                return False

    async def send_product_message(self, to: str, product: Any) -> bool:
        """Sends a rich multimedia message with product details for Telegram."""
        # Escape dynamic content for MarkdownV2
        safe_name = self._escape_markdown_v2(product.name)
        safe_description = self._escape_markdown_v2(product.description or "")
        
        caption = f"*{safe_name}*\n"
        if safe_description:
            caption += f"{safe_description}\n"
        caption += f"*Precio: \\${product.price:.2f}*\n"
        
        image_url = product.image_url or "https://via.placeholder.com/400x400.png?text=Producto"
        
        data = {
            "chat_id": to,
            "photo": image_url,
            "caption": caption,
            "parse_mode": "MarkdownV2",
        }

        if product.product_url:
            data["reply_markup"] = {
                "inline_keyboard": [[
                    {"text": "Ver detalles / Comprar", "url": product.product_url}
                ]]
            }

        logger.debug("Sending Telegram photo message to %s", to)

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.api_url}/sendPhoto", json=data)
                logger.debug("Telegram API photo response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram photo message: %s", e)
                # Fallback to text if photo fails
                return await self.send_message(to, f"{caption}\n{product.product_url or ''}")
