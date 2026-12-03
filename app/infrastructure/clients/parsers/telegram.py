"""Telegram payload parser."""

import logging
from typing import Any

from app.domain.models.message import IncomingMessage, MessageChannel

logger = logging.getLogger(__name__)


class TelegramPayloadParser:
    @staticmethod
    def parse(payload: dict[str, Any]) -> IncomingMessage | None:
        """Parses a Telegram webhook payload into an IncomingMessage."""
        try:
            # Telegram 'update' object
            # https://core.telegram.org/bots/api#update

            callback_query = payload.get("callback_query")
            if callback_query:
                user = callback_query.get("from")
                sender_id = str(user.get("id")) if user else None
                first_name = user.get("first_name", "") if user else ""
                last_name = user.get("last_name", "") if user else ""
                sender_name = f"{first_name} {last_name}".strip() or "User"
                callback_data = callback_query.get("data")
                message_id = callback_query.get("message", {}).get("message_id", "cb_query")

                if not sender_id:
                    return None

                return IncomingMessage(
                    channel=MessageChannel.TELEGRAM,
                    sender_id=sender_id,
                    sender_name=sender_name,
                    text="[Botón pulsado]",
                    external_message_id=f"cb_{message_id}",
                    callback_data=callback_data,
                )

            inline_query = payload.get("inline_query")
            if inline_query:
                user = inline_query.get("from")
                sender_id = str(user.get("id")) if user else None
                first_name = user.get("first_name", "") if user else ""
                last_name = user.get("last_name", "") if user else ""
                sender_name = f"{first_name} {last_name}".strip() or "User"
                query_id = inline_query.get("id")
                query_text = inline_query.get("query", "")

                if not sender_id or not query_id:
                    return None

                return IncomingMessage(
                    channel=MessageChannel.TELEGRAM,
                    sender_id=sender_id,
                    sender_name=sender_name,
                    text=query_text,
                    external_message_id=f"iq_{query_id}",
                    is_inline_query=True,
                    inline_query_id=query_id,
                )

            message = payload.get("message")
            if not message:
                # Could be an edited_message, etc.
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

            # ── Text and photo messages ──────────────────────────────
            # Lo escrito junto a una foto viene en `caption`. `photo` trae la misma foto en varios
            # tamaños, de menor a mayor; se guarda el `file_id` del mayor, nunca su enlace (lleva el token).
            text = message.get("text") or message.get("caption") or ""
            photo_sizes = message.get("photo") or []
            image_refs = [photo_sizes[-1]["file_id"]] if photo_sizes else []
            if not text and not image_refs:
                return None

            # Cada foto de un álbum llega en su propio aviso, y Telegram pone el texto en una sola. El
            # endpoint las junta por `album_id` para contestar una vez.
            return IncomingMessage(
                channel=MessageChannel.TELEGRAM,
                sender_id=sender_id,
                sender_name=sender_name,
                text=text,
                external_message_id=str(message_id),
                image_refs=image_refs,
                album_id=message.get("media_group_id"),
            )

        except Exception as e:
            logger.error("Error parsing Telegram payload: %s", e)
            return None
