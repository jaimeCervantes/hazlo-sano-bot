"""WhatsApp-specific payload parser.

Converts a raw WhatsApp Cloud API webhook payload into the platform-agnostic
IncomingMessage domain model consumed by MessageUseCases.handle().
"""
from typing import Optional
from app.domain.models.message import IncomingMessage, MessageChannel


class WhatsAppPayloadParser:
    """Parses a WhatsApp Cloud API webhook POST body into an IncomingMessage."""

    def parse(self, data: dict) -> Optional[IncomingMessage]:
        """Return an IncomingMessage, or None if the payload has no user message
        (e.g. it is a status-update-only event).
        """
        try:
            value = data["entry"][0]["changes"][0]["value"]

            if "messages" not in value:
                return None

            message_data = value["messages"][0]
            contact = value["contacts"][0]

            text = ""
            if "text" in message_data:
                text = message_data["text"]["body"]
            elif "interactive" in message_data:
                interactive = message_data["interactive"]
                if interactive.get("type") == "button_reply":
                    text = interactive["button_reply"]["title"]
                elif interactive.get("type") == "list_reply":
                    text = interactive["list_reply"]["title"]

            return IncomingMessage(
                channel=MessageChannel.WHATSAPP,
                sender_id=contact["wa_id"],          # phone number
                sender_name=contact["profile"]["name"],
                text=text,
                external_message_id=message_data["id"],
            )
        except (KeyError, IndexError):
            return None
