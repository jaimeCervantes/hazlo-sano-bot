"""Facebook-specific payload parser.

Converts a raw Facebook Messenger API webhook payload into the platform-agnostic
IncomingMessage domain model consumed by MessageUseCases.handle().
"""

from typing import Any

from app.domain.models.message import IncomingMessage, MessageChannel


class FacebookPayloadParser:
    """Parses a Facebook Messenger API webhook POST body into IncomingMessages."""

    def parse_all(self, data: dict) -> list[IncomingMessage]:
        """Todos los mensajes del aviso, en orden.

        Facebook agrupa eventos: varias `entry` y varios `messaging` por entrada. Leer solo el
        primero perdía, por ejemplo, el texto que llega pegado a una imagen.
        """
        if data.get("object") != "page":
            return []

        messages = []
        for entry in data.get("entry") or []:
            for event in entry.get("messaging") or []:
                parsed = self._parse_event(event)
                if parsed is not None:
                    messages.append(parsed)
        return messages

    def parse(self, data: dict) -> IncomingMessage | None:
        """El primer mensaje del aviso, o None si no trae ninguno."""
        messages = self.parse_all(data)
        return messages[0] if messages else None

    @staticmethod
    def _parse_event(event: dict[str, Any]) -> IncomingMessage | None:
        message_data = event.get("message")
        if not isinstance(message_data, dict) or message_data.get("is_echo"):
            return None

        text = message_data.get("text") or ""
        image_refs = [
            attachment["payload"]["url"]
            for attachment in message_data.get("attachments") or []
            if attachment.get("type") == "image" and (attachment.get("payload") or {}).get("url")
        ]
        if not text and not image_refs:
            return None

        try:
            sender_id = event["sender"]["id"]
            message_id = message_data["mid"]
        except (KeyError, TypeError):
            return None

        return IncomingMessage(
            channel=MessageChannel.MESSENGER,
            sender_id=sender_id,
            sender_name="Facebook User",  # FB doesn't send name in basic webhook
            text=text,
            external_message_id=message_id,
            image_refs=image_refs,
        )
