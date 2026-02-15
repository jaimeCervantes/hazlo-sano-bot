from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.infrastructure.database import get_db
from app.infrastructure.repositories import (
    PostgresUserRepository, 
    PostgresMessageRepository, 
    PostgresProductRepository, 
    PostgresOrderRepository
)
from app.infrastructure.whatsapp import WhatsAppClient
from app.infrastructure.intent_resolver import StubIntentResolver, GeminiIntentResolver
from app.use_cases.messages import MessageUseCases
from app.domain.interfaces import (
    UserRepository, 
    MessageRepository, 
    WhatsAppService, 
    IntentResolver, 
    ProductRepository, 
    OrderRepository
)


async def get_user_repository(session: AsyncSession = Depends(get_db)) -> UserRepository:
    return PostgresUserRepository(session)


async def get_message_repository(session: AsyncSession = Depends(get_db)) -> MessageRepository:
    return PostgresMessageRepository(session)

async def get_product_repository(session: AsyncSession = Depends(get_db)) -> ProductRepository:
    return PostgresProductRepository(session)

async def get_order_repository(session: AsyncSession = Depends(get_db)) -> OrderRepository:
    return PostgresOrderRepository(session)


async def get_whatsapp_service(settings: Settings = Depends(get_settings)) -> WhatsAppService:
    return WhatsAppClient(
        api_token=settings.WHATSAPP_API_TOKEN,
        phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
    )


async def get_intent_resolver(settings: Settings = Depends(get_settings)) -> IntentResolver:
    if settings.GEMINI_API_KEY:
        return GeminiIntentResolver(api_key=settings.GEMINI_API_KEY)
    return StubIntentResolver()


async def get_message_use_cases(
    user_repo: UserRepository = Depends(get_user_repository),
    message_repo: MessageRepository = Depends(get_message_repository),
    whatsapp_service: WhatsAppService = Depends(get_whatsapp_service),
    intent_resolver: IntentResolver = Depends(get_intent_resolver),
    product_repo: ProductRepository = Depends(get_product_repository),
    order_repo: OrderRepository = Depends(get_order_repository),
) -> MessageUseCases:
    return MessageUseCases(
        message_repo=message_repo, 
        user_repo=user_repo, 
        whatsapp_service=whatsapp_service, 
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo
    )
