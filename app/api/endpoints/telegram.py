"""Telegram webhook endpoint."""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from fastapi.responses import JSONResponse

from app.api.dependencies import get_telegram_albums, get_telegram_message_use_cases
from app.domain.models.message import IncomingMessage
from app.infrastructure.clients.parsers.telegram import TelegramPayloadParser
from app.use_cases.messages import MessageUseCases
from app.use_cases.messages.albums import AlbumCollector

router = APIRouter()
logger = logging.getLogger(__name__)


async def _answer_album(albums: AlbumCollector, use_cases: MessageUseCases, photo: IncomingMessage) -> None:
    """La primera foto del álbum espera a las demás y lo atiende completo; las otras no hacen nada."""
    album = await albums.collect(photo)
    if album is not None:
        await use_cases.handle(album)


@router.post("/webhook")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    use_cases: MessageUseCases = Depends(get_telegram_message_use_cases),
    albums: AlbumCollector = Depends(get_telegram_albums),
):
    """Webhook for Telegram messages."""
    try:
        payload = await request.json()
        logger.debug("Received Telegram webhook: %s", payload)

        incoming_msg = TelegramPayloadParser.parse(payload)

        if incoming_msg:
            logger.info("Processing Telegram message/query from %s: %s", incoming_msg.sender_id, incoming_msg.text)
            if incoming_msg.is_inline_query:
                background_tasks.add_task(use_cases.handle_inline_query, incoming_msg)
            elif incoming_msg.album_id:
                background_tasks.add_task(_answer_album, albums, use_cases, incoming_msg)
            else:
                background_tasks.add_task(use_cases.handle, incoming_msg)

        return JSONResponse(content={"status": "ok"}, status_code=status.HTTP_200_OK)

    except Exception as e:
        logger.exception("Error in telegram_webhook: %s", e)
        # Always return 200 to Telegram to prevent retries on failed resolution
        return JSONResponse(content={"status": "error", "message": str(e)}, status_code=status.HTTP_200_OK)
