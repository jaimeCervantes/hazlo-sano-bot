import hashlib
import hmac
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response

from app.api.dependencies import get_facebook_message_use_cases
from app.core.config import Settings, get_settings
from app.infrastructure.clients.parsers.facebook import FacebookPayloadParser
from app.use_cases.messages import MessageUseCases

logger = logging.getLogger(__name__)

router = APIRouter()
_parser = FacebookPayloadParser()


@router.get("/webhook")
async def verify_webhook(
    request: Request,
    settings: Settings = Depends(get_settings),
):
    """Verify the webhook with Facebook Messenger API."""
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == settings.FACEBOOK_VERIFY_TOKEN:
        logger.info("Facebook Webhook verified successfully")
        return Response(content=str(int(challenge)), media_type="text/plain")

    logger.warning("Facebook Webhook verification failed (mode=%s)", mode)
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def handle_message(
    request: Request,
    background_tasks: BackgroundTasks,
    message_use_cases: MessageUseCases = Depends(get_facebook_message_use_cases),
    settings: Settings = Depends(get_settings),
):
    """Receive incoming messages from Facebook Messenger API."""
    try:
        body = await request.body()

        # Verify X-Hub-Signature-256 if APP_SECRET is set
        signature = request.headers.get("X-Hub-Signature-256")
        if settings.FACEBOOK_APP_SECRET and signature:
            expected_signature = (
                "sha256=" + hmac.new(settings.FACEBOOK_APP_SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()
            )
            if not hmac.compare_digest(expected_signature, signature):
                logger.warning("Facebook Webhook signature verification failed")
                raise HTTPException(status_code=403, detail="Invalid signature")

        data = await request.json()
        messages = _parser.parse_all(data)
        if not messages:
            logger.debug("Ignoring non-message Facebook event")
            return Response(content="EVENT_RECEIVED", status_code=200, media_type="text/plain")

        # Las tareas de fondo corren una tras otra en el orden en que se agregan: la imagen se
        # atiende antes que el texto que llegó con ella.
        logger.info("Received %d Facebook message(s), scheduling background tasks", len(messages))
        for incoming in messages:
            background_tasks.add_task(message_use_cases.handle, incoming)
        return Response(content="EVENT_RECEIVED", status_code=200, media_type="text/plain")
    except Exception as e:
        logger.error("Error receiving Facebook webhook payload: %s", e)
        return {"status": "error", "message": "Failed to receive payload"}
