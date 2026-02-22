import logging
import traceback
import httpx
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
                try:
                    logger.error("Response body: %s", response.text)
                except:
                    pass
                logger.error(traceback.format_exc())
                return False

    def format_whatsapp_number(self, phone: str) -> str:
        cleaned = "".join(filter(str.isdigit, phone))
        if cleaned.startswith("521") and len(cleaned) == 13:
            cleaned = "52" + cleaned[3:]
        elif cleaned.startswith("549") and len(cleaned) == 13:
            cleaned = "54" + cleaned[3:]
        return cleaned
