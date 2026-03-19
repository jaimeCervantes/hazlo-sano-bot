import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response

from app.api.dependencies import get_whatsapp_message_use_cases
from app.core.config import Settings, get_settings
from app.infrastructure.clients.parsers.whatsapp import WhatsAppPayloadParser
from app.use_cases.messages import MessageUseCases

logger = logging.getLogger(__name__)

router = APIRouter()
_parser = WhatsAppPayloadParser()


@router.get("/webhook")
async def verify_webhook(
    request: Request,
    settings: Settings = Depends(get_settings),
):
    """Verify the webhook with WhatsApp Cloud API."""
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
        logger.info("Webhook verified successfully")
        return Response(content=str(int(challenge)), media_type="text/plain")

    logger.warning("Webhook verification failed (mode=%s)", mode)
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def handle_message(
    request: Request,
    background_tasks: BackgroundTasks,
    message_use_cases: MessageUseCases = Depends(get_whatsapp_message_use_cases),
):
    """Receive incoming messages from WhatsApp Cloud API and process in background."""
    try:
        data = await request.json()
        incoming = _parser.parse(data)
        if incoming is None:
            logger.debug("Ignoring non-message WhatsApp event")
            return {"status": "success"}
        logger.info("Received WhatsApp message, scheduling background task")
        background_tasks.add_task(message_use_cases.handle, incoming)
        return {"status": "success"}
    except Exception as e:
        logger.error("Error receiving webhook payload: %s", e)
        return {"status": "error", "message": "Failed to receive payload"}
