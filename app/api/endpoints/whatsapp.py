import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, BackgroundTasks

from app.core.config import Settings, get_settings
from app.use_cases.messages import MessageUseCases
from app.api import dependencies

logger = logging.getLogger(__name__)

router = APIRouter()


async def process_webhook_background(data: dict):
    """Process the webhook payload in a background task with a fresh DB session."""
    from app.infrastructure.database import AsyncSessionLocal
    from app.infrastructure.repositories import (
        PostgresUserRepository,
        PostgresMessageRepository,
        PostgresProductRepository,
        PostgresOrderRepository,
    )
    from app.infrastructure.whatsapp import WhatsAppClient
    from app.infrastructure.intent_resolver import GeminiIntentResolver, StubIntentResolver
    from app.use_cases.messages import MessageUseCases
    from app.core.config import get_settings

    settings = get_settings()
    
    try:
        async with AsyncSessionLocal() as session:
            user_repo = PostgresUserRepository(session)
            message_repo = PostgresMessageRepository(session)
            product_repo = PostgresProductRepository(session)
            order_repo = PostgresOrderRepository(session)

            whatsapp_service = WhatsAppClient(
                api_token=settings.WHATSAPP_API_TOKEN,
                phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
            )

            if settings.GEMINI_API_KEY:
                intent_resolver = GeminiIntentResolver(api_key=settings.GEMINI_API_KEY)
            else:
                intent_resolver = StubIntentResolver()

            use_cases = MessageUseCases(
                message_repo=message_repo,
                user_repo=user_repo,
                whatsapp_service=whatsapp_service,
                intent_resolver=intent_resolver,
                product_repo=product_repo,
                order_repo=order_repo,
            )

            await use_cases.process_incoming_message(data)
    except Exception as e:
        logger.exception("Error in background webhook processing: %s", e)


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
):
    """Receive incoming messages from WhatsApp Cloud API and process in background."""
    try:
        data = await request.json()
        logger.info("Received WhatsApp webhook POST, scheduling background task")
        background_tasks.add_task(process_webhook_background, data)
        return {"status": "success"}
    except Exception as e:
        logger.error("Error receiving webhook payload: %s", e)
        # Still return 200 to avoid retries if the payload is malformed
        return {"status": "error", "message": "Failed to receive payload"}
