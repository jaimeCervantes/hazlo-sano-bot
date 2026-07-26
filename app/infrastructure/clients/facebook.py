"""Facebook messaging client for sending messages."""

import contextlib
import logging
import traceback

import httpx

from app.core.config import get_settings
from app.domain.models.product_url import resolve_image_url
from app.domain.ports.services import MessagingService

logger = logging.getLogger(__name__)


class FacebookClient(MessagingService):
    def __init__(self, page_access_token: str, page_id: str):
        # The Facebook Messenger API for sending messages is graph.facebook.com/vX.X/me/messages
        # Usually it requires `access_token` as query param or Bearer token.
        self.api_url = "https://graph.facebook.com/v21.0/me/messages"
        self.access_token = page_access_token
        self.page_id = page_id
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    async def send_message(self, to: str, content: str) -> bool:
        data = {
            "recipient": {"id": to},
            "message": {"text": content},
            "messaging_type": "RESPONSE",
        }

        logger.debug("Sending message to %s with payload: %s", to, data)

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(self.api_url, headers=self.headers, json=data)
                logger.debug("Facebook API response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending Facebook message to %s: %s", to, e)
                with contextlib.suppress(Exception):
                    logger.error("Response body: %s", response.text)
                logger.error(traceback.format_exc())
                return False

    async def start_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        # Facebook uses sender_action for typing indicators
        data = {"recipient": {"id": to}, "sender_action": "typing_on"}

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(self.api_url, headers=self.headers, json=data)
                logger.debug("Facebook API typing indicator response [%s]: %s", response.status_code, response.text)
            except httpx.HTTPError as e:
                logger.error("Error sending Facebook typing_on: %s", e)

    async def stop_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        data = {"recipient": {"id": to}, "sender_action": "typing_off"}

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(self.api_url, headers=self.headers, json=data)
                logger.debug("Facebook API typing indicator response [%s]: %s", response.status_code, response.text)
            except httpx.HTTPError as e:
                logger.error("Error sending Facebook typing_off: %s", e)

    async def send_product_message(self, to: str, product) -> bool:
        """Sends a rich multimedia message with product details for Facebook."""
        title = product.name[:80]
        subtitle = f"${product.price:.2f}"
        if product.description:
            subtitle += f" - {product.description}"
        subtitle = subtitle[:80]

        image_url = resolve_image_url(
            product.image_url,
            product.seller.logo_url if getattr(product, "seller", None) else None,
            fallback=get_settings().DEFAULT_PRODUCT_IMAGE_URL,
        )
        product_url = product.product_url or "https://example.com"

        data = {
            "recipient": {"id": to},
            "message": {
                "attachment": {
                    "type": "template",
                    "payload": {
                        "template_type": "generic",
                        "elements": [
                            {
                                "title": title,
                                "image_url": image_url,
                                "subtitle": subtitle,
                                "default_action": {
                                    "type": "web_url",
                                    "url": product_url,
                                    "webview_height_ratio": "tall",
                                },
                                "buttons": [{"type": "web_url", "url": product_url, "title": "Ver detalles"}],
                            }
                        ],
                    },
                }
            },
        }

        logger.debug("Sending Facebook product message to %s with payload: %s", to, data)

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(self.api_url, headers=self.headers, json=data)
                logger.debug("Facebook API product message response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending Facebook product message to %s: %s", to, e)
                with contextlib.suppress(Exception):
                    logger.error("Response body: %s", response.text)
                logger.error(traceback.format_exc())
                return False

    async def send_options_message(self, to: str, text: str, options: list[dict[str, str]]) -> bool:
        """Fallback for Facebook: sends as plain text list for now."""
        content = text + "\n\n" + "\n".join([f"• {opt['title']}" for opt in options])
        return await self.send_message(to, content)
