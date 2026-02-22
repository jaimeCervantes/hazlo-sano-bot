import logging
from fastapi import APIRouter, Depends, HTTPException, Request, Response, BackgroundTasks
from app.core.config import Settings, get_settings
from app.use_cases.messages import MessageUseCases
from app.api.dependencies import get_message_use_cases

logger = logging.getLogger(__name__)

router = APIRouter()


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
    message_use_cases: MessageUseCases = Depends(get_message_use_cases)
):
    """Receive incoming messages from WhatsApp Cloud API and process in background."""
    try:
        data = await request.json()
        logger.info("Received WhatsApp webhook POST, scheduling background task")
        background_tasks.add_task(message_use_cases.process_incoming_message, data)
        return {"status": "success"}
    except Exception as e:
        logger.error("Error receiving webhook payload: %s", e)
        # Still return 200 to avoid retries if the payload is malformed
        return {"status": "error", "message": "Failed to receive payload"}
