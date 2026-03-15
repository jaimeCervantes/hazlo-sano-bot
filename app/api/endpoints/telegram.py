"""Telegram webhook endpoint.
"""
import logging
from fastapi import APIRouter, Request, Depends, BackgroundTasks, status
from fastapi.responses import JSONResponse
from app.api.dependencies import get_telegram_message_use_cases
from app.use_cases.messages import MessageUseCases
from app.infrastructure.clients.parsers.telegram import TelegramPayloadParser

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/webhook")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    use_cases: MessageUseCases = Depends(get_telegram_message_use_cases),
):
    """Webhook for Telegram messages."""
    try:
        payload = await request.json()
        logger.debug("Received Telegram webhook: %s", payload)
        
        incoming_msg = TelegramPayloadParser.parse(payload)
        
        if incoming_msg:
            logger.info("Processing Telegram message from %s: %s", incoming_msg.sender_id, incoming_msg.text)
            background_tasks.add_task(use_cases.handle, incoming_msg)
            
        return JSONResponse(content={"status": "ok"}, status_code=status.HTTP_200_OK)
        
    except Exception as e:
        logger.exception("Error in telegram_webhook: %s", e)
        # Always return 200 to Telegram to prevent retries on failed resolution
        return JSONResponse(content={"status": "error", "message": str(e)}, status_code=status.HTTP_200_OK)
