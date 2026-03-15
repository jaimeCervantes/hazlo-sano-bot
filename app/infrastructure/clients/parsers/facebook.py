"""Facebook-specific payload parser.

Converts a raw Facebook Messenger API webhook payload into the platform-agnostic
IncomingMessage domain model consumed by MessageUseCases.handle().
"""
from typing import Optional
from app.domain.models.message import IncomingMessage, MessageChannel

class FacebookPayloadParser:
    """Parses a Facebook Messenger API webhook POST body into an IncomingMessage."""

    def parse(self, data: dict) -> Optional[IncomingMessage]:
        """Return an IncomingMessage, or None if the payload has no user message
        (e.g. it is a delivery receipt or non-text event).
        """
        try:
            if data.get("object") != "page":
                return None

            entry = data["entry"][0]
            messaging_event = entry["messaging"][0]

            if "message" not in messaging_event:
                return None

            message_data = messaging_event["message"]
            if "text" not in message_data:
                return None

            sender_id = messaging_event["sender"]["id"]
            text = message_data["text"]
            message_id = message_data["mid"]

            return IncomingMessage(
                channel=MessageChannel.MESSENGER,
                sender_id=sender_id,
                sender_name="Facebook User",  # FB doesn't send name in basic webhook
                text=text,
                external_message_id=message_id,
            )
        except (KeyError, IndexError):
            return None
