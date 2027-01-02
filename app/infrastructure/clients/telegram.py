"""Telegram client for sending messages."""

import asyncio
import contextlib
import logging
import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.domain.models.product_caption import fit_caption
from app.domain.models.product_url import get_formatted_product_url, resolve_image_url
from app.domain.ports.services import MessagingService
from app.infrastructure.clients.http_errors import describe_http_error

logger = logging.getLogger(__name__)

# MarkdownV2 special characters that must be escaped in plain text.
_SPECIAL_CHARS = r"_*[]()~`>#+-=|{}.!\\"

# Regex that recognises intentional MarkdownV2 formatting spans.
# Order matters: longer / more specific patterns first.
_MD_TOKEN_RE = re.compile(
    r"(?s)"
    r"```.*?```"  # fenced code block
    r"|`[^`]+`"  # inline code
    r"|\|\|.+?\|\|"  # spoiler ||text||
    r"|\*\*\*.+?\*\*\*"  # bold-italic ***text***
    r"|\*\*.+?\*\*"  # bold **text** (common markdown)
    r"|\*[^*]+\*"  # bold *text* (MarkdownV2 native)
    r"|__[^_]+__"  # underline __text__
    r"|_[^_]+_"  # italic _text_
    r"|~[^~]+~"  # strikethrough ~text~
    r"|\[[^\]]+\]\([^)]+\)"  # inline link [text](url)
)


def _strip_pre_escapes(text: str) -> str:
    r"""Remove backslash-escapes the AI may have already applied.

    Gemini sometimes pre-escapes MarkdownV2 special chars (e.g. ``\.``
    ``\!`` ``\-``).  We need a clean string so our own escaping does not
    produce double-escapes like ``\\.`` which Telegram renders literally.
    """
    return re.sub(r"\\([" + re.escape(_SPECIAL_CHARS) + r"])", r"\1", text)


def _escape_plain(text: str) -> str:
    """Escape every MarkdownV2 special char in a plain-text segment."""
    if not text:
        return ""
    escaped = text
    # Backslash first to avoid double-escaping.
    escaped = escaped.replace("\\", "\\\\")
    for ch in _SPECIAL_CHARS:
        if ch == "\\":
            continue
        escaped = escaped.replace(ch, f"\\{ch}")
    return escaped


def _escape_inner(inner: str, keep: str = "") -> str:
    """Escape special chars inside a formatting span, preserving its delimiters."""
    escaped = inner
    escaped = escaped.replace("\\", "\\\\")
    for ch in _SPECIAL_CHARS:
        if ch == "\\" or ch in keep:
            continue
        escaped = escaped.replace(ch, f"\\{ch}")
    return escaped


def _process_token(tok: str) -> str:
    """Escape inner content of a formatting token, keeping delimiters intact."""
    # Code blocks / inline code: content is literal.
    if tok.startswith("```"):
        return tok
    if tok.startswith("`"):
        return tok
    # Spoiler ||text||
    if tok.startswith("||") and tok.endswith("||"):
        return f"||{_escape_inner(tok[2:-2])}||"
    # Bold-italic ***text***
    if tok.startswith("***") and tok.endswith("***"):
        return f"***{_escape_inner(tok[3:-3], keep='*')}***"
    # Bold **text** → convert to single * for MarkdownV2
    if tok.startswith("**") and tok.endswith("**") and not tok.startswith("***"):
        return f"*{_escape_inner(tok[2:-2], keep='*')}*"
    # Bold *text*
    if tok.startswith("*") and tok.endswith("*"):
        return f"*{_escape_inner(tok[1:-1], keep='*')}*"
    # Underline __text__
    if tok.startswith("__") and tok.endswith("__"):
        return f"__{_escape_inner(tok[2:-2], keep='_')}__"
    # Italic _text_
    if tok.startswith("_") and tok.endswith("_"):
        return f"_{_escape_inner(tok[1:-1], keep='_')}_"
    # Strikethrough ~text~
    if tok.startswith("~") and tok.endswith("~"):
        return f"~{_escape_inner(tok[1:-1], keep='~')}~"
    # Link [text](url)
    m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", tok)
    if m:
        return f"[{_escape_inner(m.group(1))}]({m.group(2)})"
    return tok


def escape_markdown_v2(text: str) -> str:
    """Escape a string for Telegram MarkdownV2 **preserving** intentional
    formatting (bold, italic, code, links, etc.).

    Use this for AI-generated content that already contains formatting markers.
    For raw user data that will be wrapped in delimiters manually, use the
    simpler ``_escape_markdown_v2`` instance method instead.
    """
    if not text:
        return ""
    # Strip any escaping the AI already applied to avoid double-escaping.
    text = _strip_pre_escapes(text)
    parts: list[str] = []
    last = 0
    for m in _MD_TOKEN_RE.finditer(text):
        s, e = m.span()
        if s > last:
            parts.append(_escape_plain(text[last:s]))
        parts.append(_process_token(m.group(0)))
        last = e
    if last < len(text):
        parts.append(_escape_plain(text[last:]))
    return "".join(parts)


class TelegramClient(MessagingService):
    """Ningún registro de aquí lleva el texto de un `httpx.HTTPError` ni su traza: pueden traer el token del bot."""

    def __init__(self, bot_token: str):
        self.api_url = f"https://api.telegram.org/bot{bot_token}"
        self.headers = {
            "Content-Type": "application/json",
        }
        self._typing_tasks: dict[str, asyncio.Task] = {}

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

    async def answer_inline_query(self, inline_query_id: str, products: list[Any], settings: Any) -> bool:
        """Answers a Telegram inline query with a list of results based on products.

        Args:
            inline_query_id: Unique identifier for the answered query.
            products: List of products to format.
            settings: Settings containing the product URL message and default image URL.
        """
        results = []
        for p in products:
            result_id = str(p.id)
            image_url = resolve_image_url(
                p.image_url,
                p.seller.logo_url if p.seller else None,
                fallback=settings.DEFAULT_PRODUCT_IMAGE_URL,
            )

            # Format price safely
            safe_price = f"${p.price:.2f}"
            description = f"Precio: {safe_price} | {p.description or ''}"
            if len(description) > 100:
                description = description[:97] + "..."

            msg_text = (
                f"*{self._escape_markdown_v2(p.name)}*\n"
                f"Precio: *{self._escape_markdown_v2(safe_price)}*\n\n"
                f"{self._escape_markdown_v2(p.description or '')}"
            )

            product_url = p.product_url or "https://hazlosano.com/"
            formatted_product_url = get_formatted_product_url(product_url, settings.PRODUCT_URL_MESSAGE)

            result = {
                "type": "article",
                "id": result_id,
                "title": p.name,
                "description": description,
                "thumbnail_url": image_url,
                "input_message_content": {
                    "message_text": msg_text,
                    "parse_mode": "MarkdownV2",
                    "link_preview_options": {"url": image_url, "prefer_large_media": True, "show_above_text": True},
                },
                "reply_markup": {"inline_keyboard": [[{"text": "🛒 Ver detalles / Comprar", "url": formatted_product_url}]]},
            }
            results.append(result)

        data = {
            "inline_query_id": inline_query_id,
            "results": results,
            "cache_time": 300,  # Cache results for 5 minutes
        }

        logger.debug("Answering Telegram inline query %s with %d results", inline_query_id, len(results))

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.api_url}/answerInlineQuery", json=data)
                logger.debug("Telegram API inline query response [%s]: %s", response.status_code, response.text)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error answering Telegram inline query %s: %s", inline_query_id, describe_http_error(e))
                return False

    async def send_message(self, to: str, content: str) -> bool:
        safe_content = escape_markdown_v2(content)
        data = {
            "chat_id": to,
            "text": safe_content,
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
                    logger.error(
                        "Error sending Telegram message (plain fallback) to %s: %s", to, describe_http_error(e2)
                    )
                    return False
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram message to %s: %s", to, describe_http_error(e))
                return False

    async def _send_typing_indicator(self, to: str) -> bool:
        """One-off call to Telegram sendChatAction 'typing'."""
        data = {"chat_id": to, "action": "typing"}

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.api_url}/sendChatAction", json=data)
                logger.debug("Telegram API typing indicator response [%s]: %s", response.status_code, response.text)
                # No raise_for_status here to avoid crashing the background loop on a single transient error
                return response.status_code == 200
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram typing indicator: %s", describe_http_error(e))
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

    async def start_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        """Starts a background loop to keep the typing indicator alive."""
        if to in self._typing_tasks:
            # Task already running for this user/chat
            return

        # Start background task
        task = asyncio.create_task(self._keep_typing_alive(to))
        self._typing_tasks[to] = task

    async def stop_typing_indicator(self, to: str, message_id: str | None = None) -> None:
        """Cancels the background typing refresh task."""
        task = self._typing_tasks.pop(to, None)
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def send_product_message(self, to: str, product: Any) -> bool:
        """Sends a rich multimedia message with product details for Telegram."""
        # Escape dynamic content for MarkdownV2
        safe_name = self._escape_markdown_v2(product.name)
        safe_description = self._escape_markdown_v2(product.description or "")
        safe_price = self._escape_markdown_v2(f"${product.price:.2f}")
        # El pie de foto tiene que caber en los 1024 caracteres que acepta Telegram. Pasarse no lo
        # recorta: rechaza el envío con un 400, la ficha cae al camino de texto de más abajo y el
        # producto llega sin su imagen. Lo que cede espacio es la descripción; el nombre y el
        # precio no, y la descripción entera sigue a un toque en el botón de detalles.
        caption = fit_caption(
            head=f"Según lo que buscas, estas opción podría gustarte:\n*{safe_name}*\n",
            description=f"{safe_description}\n" if safe_description else "",
            tail=f"*Precio: {safe_price}*\n",
        )

        settings = get_settings()
        image_url = resolve_image_url(
            product.image_url,
            product.seller.logo_url if product.seller else None,
            fallback=settings.DEFAULT_PRODUCT_IMAGE_URL,
        )

        data = {
            "chat_id": to,
            "photo": image_url,
            "caption": caption,
            "parse_mode": "MarkdownV2",
        }

        if product.product_url:
            formatted_url = get_formatted_product_url(product.product_url, settings.PRODUCT_URL_MESSAGE)
            data["reply_markup"] = {
                "inline_keyboard": [[{"text": "Ver detalles / Comprar", "url": formatted_url}]]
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
                    # También recortado: si no, este segundo intento se estrella contra el mismo
                    # límite y son dos llamadas para acabar igual. Así queda para lo que se
                    # escribió — un problema de escapado de MarkdownV2.
                    plain_caption = fit_caption(
                        head=f"{product.name}\n",
                        description=f"{product.description}\n" if product.description else "",
                        tail=f"Precio: ${product.price:.2f}\n",
                    )
                    plain_data = {"chat_id": to, "photo": image_url, "caption": plain_caption}
                    if product.product_url:
                        plain_data["reply_markup"] = data.get("reply_markup")
                    response = await client.post(f"{self.api_url}/sendPhoto", json=plain_data)
                    response.raise_for_status()
                    return True
                except httpx.HTTPError as e2:
                    logger.error("Error sending Telegram photo (plain fallback): %s", describe_http_error(e2))
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram photo message: %s", describe_http_error(e))

        # Última red: la recomendación vale más que su foto. Si la imagen no se pudo enviar por
        # lo que sea (URL caída, formato que Telegram no acepta, la propia API fallando), el
        # producto igual llega como texto. Antes se devolvía False y el usuario nunca se
        # enteraba de que existía ese producto.
        logger.warning("Falling back to text for product %s", product.name)
        return await self.send_message(
            to, f"{product.name}\nPrecio: ${product.price:.2f}\n{product.product_url or ''}"
        )

    async def send_options_message(self, to: str, text: str, options: list[dict[str, str]]) -> bool:
        """Send a message with inline buttons in Telegram."""
        safe_text = escape_markdown_v2(text)

        keyboard = []
        for opt in options:
            keyboard.append([{"text": opt["title"], "callback_data": opt["id"]}])

        data = {
            "chat_id": to,
            "text": safe_text,
            "parse_mode": "MarkdownV2",
            "reply_markup": {"inline_keyboard": keyboard},
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.api_url}/sendMessage", json=data)
                response.raise_for_status()
                return True
            except httpx.HTTPError as e:
                logger.error("Error sending Telegram options message: %s", describe_http_error(e))
                # Fallback to plain text if MarkdownV2 fails
                try:
                    plain_data = {"chat_id": to, "text": text, "reply_markup": {"inline_keyboard": keyboard}}
                    response = await client.post(f"{self.api_url}/sendMessage", json=plain_data)
                    response.raise_for_status()
                    return True
                except httpx.HTTPError:
                    return False
