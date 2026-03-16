"""Telegram client for sending messages.
"""
import asyncio
import logging
import httpx
import traceback
from typing import Any, Optional, Dict
from app.domain.ports.services import MessagingService

logger = logging.getLogger(__name__)

class TelegramClient(MessagingService):
    def __init__(self, bot_token: str):
        self.api_url = f"https://api.telegram.org/bot{bot_token}"
        self.headers = {
            "Content-Type": "application/json",
        }
        self._typing_tasks: Dict[str, asyncio.Task] = {}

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
        # safe_content = self._escape_markdown_v2(content)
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
            except httpx.HTTPStatusError:
                # Fallback: send as plain text without parse_mode
                logger.warning("MarkdownV2 send failed, retrying as plain text")
                try:
                    plain_data = {"chat_id": to, "text": content}
                    response = await client.post(f"{self.api_url}/sendMessage", json=plain_data)
                    response.raise_for_status()
                    return True
                except httpx.HTTPError as e2:
                    logger.error("Error sending Telegram message (plain fallback) to %s: %s", to, e2)
                    return False
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram message to %s: %s", to, e)
                logger.error(traceback.format_exc())
                return False

    async def _send_typing_indicator(self, to: str) -> bool:
        """One-off call to Telegram sendChatAction 'typing'."""
        data = {
            "chat_id": to,
            "action": "typing"
        }
     
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.api_url}/sendChatAction", json=data)
                logger.debug("Telegram API typing indicator response [%s]: %s", response.status_code, response.text)
                # No raise_for_status here to avoid crashing the background loop on a single transient error
                return response.status_code == 200
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram typing indicator: %s", e)
                return False

    async def _keep_typing_alive(self, to: str):
        """Loop that sends typing action every 4 seconds."""
        try:
            while True:
                await self._send_typing_indicator(to)
                await asyncio.sleep(4)
        except asyncio.CancelledError:
            # Expected when stop_typing_indicator is called
            pass

    async def start_typing_indicator(self, to: str, message_id: Optional[str] = None) -> None:
        """Starts a background loop to keep the typing indicator alive."""
        if to in self._typing_tasks:
            # Task already running for this user/chat
            return

        # Start background task
        task = asyncio.create_task(self._keep_typing_alive(to))
        self._typing_tasks[to] = task

    async def stop_typing_indicator(self, to: str, message_id: Optional[str] = None) -> None:
        """Cancels the background typing refresh task."""
        task = self._typing_tasks.pop(to, None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def send_product_message(self, to: str, product: Any) -> bool:
        """Sends a rich multimedia message with product details for Telegram."""
        # Escape dynamic content for MarkdownV2
        safe_name = self._escape_markdown_v2(product.name)
        safe_description = self._escape_markdown_v2(product.description or "")
        safe_price = self._escape_markdown_v2(f"${product.price:.2f}")
        
        caption = f"*{safe_name}*\n"
        if safe_description:
            caption += f"{safe_description}\n"
        caption += f"*Precio: {safe_price}*\n"
        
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
            except httpx.HTTPStatusError:
                # Fallback: send photo without parse_mode
                logger.warning("MarkdownV2 photo send failed, retrying without parse_mode")
                try:
                    plain_caption = f"{product.name}\n"
                    if product.description:
                        plain_caption += f"{product.description}\n"
                    plain_caption += f"Precio: ${product.price:.2f}\n"
                    plain_data = {"chat_id": to, "photo": image_url, "caption": plain_caption}
                    if product.product_url:
                        plain_data["reply_markup"] = data.get("reply_markup")
                    response = await client.post(f"{self.api_url}/sendPhoto", json=plain_data)
                    response.raise_for_status()
                    return True
                except httpx.HTTPError as e2:
                    logger.error("Error sending Telegram photo (plain fallback): %s", e2)
                    return False
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram photo message: %s", e)
                return await self.send_message(to, f"{product.name}\nPrecio: ${product.price:.2f}\n{product.product_url or ''}")

