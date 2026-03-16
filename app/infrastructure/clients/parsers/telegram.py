"""Telegram payload parser.
"""
import logging
from typing import Any, Optional
from app.domain.models.message import IncomingMessage, MessageChannel

logger = logging.getLogger(__name__)

class TelegramPayloadParser:
    @staticmethod
    def parse(payload: dict[str, Any]) -> Optional[IncomingMessage]:
        """Parses a Telegram webhook payload into an IncomingMessage."""
        try:
            # Telegram 'update' object
            # https://core.telegram.org/bots/api#update
            
            message = payload.get("message")
            if not message:
                # Could be an edited_message, callback_query, etc.
                return None
            
            chat = message.get("chat")
            user = message.get("from")
            message_id = message.get("message_id")
            
            if not chat or not message_id:
                return None
            
            # sender_id: chat_id is used for replies
            sender_id = str(chat.get("id"))
            
            # sender_name: from 'from' field if available
            sender_name = "User"
            if user:
                first_name = user.get("first_name", "")
                last_name = user.get("last_name", "")
                sender_name = f"{first_name} {last_name}".strip() or "User"

            # ── Location messages ────────────────────────────────────
            location = message.get("location")
            if location:
                lat = location.get("latitude")
                lng = location.get("longitude")
                if lat is not None and lng is not None:
                    return IncomingMessage(
                        channel=MessageChannel.TELEGRAM,
                        sender_id=sender_id,
                        sender_name=sender_name,
                        text="📍 Ubicación compartida",
                        external_message_id=str(message_id),
                        latitude=float(lat),
                        longitude=float(lng),
                    )

            # ── Text messages ────────────────────────────────────────
            text = message.get("text")
            if not text:
                return None

            return IncomingMessage(
                channel=MessageChannel.TELEGRAM,
                sender_id=sender_id,
                sender_name=sender_name,
                text=text,
                external_message_id=str(message_id),
            )
            
        except Exception as e:
            logger.error("Error parsing Telegram payload: %s", e)
            return None
