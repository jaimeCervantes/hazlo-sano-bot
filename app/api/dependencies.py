from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.ports import repositories, services
from app.infrastructure.clients.embeddings import GeminiEmbeddingService
from app.infrastructure.clients.facebook import FacebookClient
from app.infrastructure.clients.gemini import GeminiIntentResolver, StubIntentResolver
from app.infrastructure.clients.images import HttpImageFetcher, TelegramImageFetcher
from app.infrastructure.clients.prompts.hazlo_sano import HazloSanoPromptProvider
from app.infrastructure.clients.prompts.telegram import TelegramPromptProvider
from app.infrastructure.clients.telegram import TelegramClient
from app.infrastructure.clients.whatsapp import WhatsAppClient
from app.infrastructure.database import get_db
from app.infrastructure.db.repositories.ai_log import PostgresAiTrainingLogRepository
from app.infrastructure.db.repositories.message import PostgresMessageRepository
from app.infrastructure.db.repositories.order import PostgresOrderRepository
from app.infrastructure.db.repositories.post_product import PostgresPostProductRepository
from app.infrastructure.db.repositories.practice import PostgresPracticeRepository
from app.infrastructure.db.repositories.product import PostgresProductRepository  # noqa: F401
from app.infrastructure.db.repositories.prompt import PostgresPromptRepository
from app.infrastructure.db.repositories.recommendation import PostgresRecommendationRepository
from app.infrastructure.db.repositories.user import PostgresUserRepository
from app.use_cases.messages import MessageUseCases
from app.use_cases.messages.albums import AlbumCollector
from app.use_cases.products import ProductUseCases

# Una sola espera por proceso: las fotos de un álbum llegan en peticiones distintas.
_telegram_albums = AlbumCollector()


def get_telegram_albums() -> AlbumCollector:
    return _telegram_albums


async def get_user_repository(session: AsyncSession = Depends(get_db)) -> repositories.UserRepository:
    return PostgresUserRepository(session)


async def get_message_repository(session: AsyncSession = Depends(get_db)) -> repositories.MessageRepository:
    return PostgresMessageRepository(session)


async def get_order_repository(session: AsyncSession = Depends(get_db)) -> repositories.OrderRepository:
    return PostgresOrderRepository(session)


async def get_product_repository(session: AsyncSession = Depends(get_db)) -> repositories.ProductRepository:
    # El catálogo vive en `posts`, compartido con el sitio comida-justa. `PostgresProductRepository`
    # (tabla `products`) queda como referencia hasta que esa tabla se elimine.
    return PostgresPostProductRepository(session)


async def get_practice_repository(session: AsyncSession = Depends(get_db)) -> repositories.PracticeRepository:
    # El catálogo de prácticas lo administra comida-justa; aquí sólo se lee.
    return PostgresPracticeRepository(session)


async def get_ai_log_repository(session: AsyncSession = Depends(get_db)) -> repositories.AiTrainingLogRepository:
    return PostgresAiTrainingLogRepository(session)


async def get_recommendation_repository(
    session: AsyncSession = Depends(get_db),
) -> repositories.RecommendationRepository:
    return PostgresRecommendationRepository(session)


async def get_prompt_repository(session: AsyncSession = Depends(get_db)) -> repositories.PromptRepository:
    return PostgresPromptRepository(session)


async def get_whatsapp_messaging_service(settings=Depends(get_settings)) -> services.MessagingService:
    return WhatsAppClient(api_token=settings.WHATSAPP_API_TOKEN, phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID)


async def get_facebook_messaging_service(settings: Settings = Depends(get_settings)) -> services.MessagingService:
    return FacebookClient(page_access_token=settings.FACEBOOK_PAGE_ACCESS_TOKEN, page_id=settings.FACEBOOK_PAGE_ID)


async def get_telegram_messaging_service(settings: Settings = Depends(get_settings)) -> services.MessagingService:
    return TelegramClient(settings.TELEGRAM_BOT_TOKEN)


async def get_whatsapp_prompt_provider(
    prompt_repo: repositories.PromptRepository = Depends(get_prompt_repository),
    settings: Settings = Depends(get_settings),
) -> services.PromptProvider:
    name = getattr(settings, "WHATSAPP_SYSTEM_INSTRUCTIONS_NAME", "hazlo_sano")
    return HazloSanoPromptProvider(prompt_repo, prompt_name=name)


async def get_telegram_prompt_provider(
    prompt_repo: repositories.PromptRepository = Depends(get_prompt_repository),
    settings: Settings = Depends(get_settings),
) -> services.PromptProvider:
    name = getattr(settings, "TELEGRAM_SYSTEM_INSTRUCTIONS_NAME", "telegram")
    return TelegramPromptProvider(prompt_repo, prompt_name=name)


async def _get_intent_resolver(
    settings: Settings,
    ai_log_repo: repositories.AiTrainingLogRepository,
    prompt_provider: services.PromptProvider,
    image_fetcher: services.ImageFetcher | None = None,
) -> services.IntentResolver:
    if settings.GEMINI_API_KEY and settings.GEMINI_MODEL:
        return GeminiIntentResolver(
            api_key=settings.GEMINI_API_KEY,
            prompt_provider=prompt_provider,
            ai_training_log_repo=ai_log_repo,
            model=settings.GEMINI_MODEL,
            image_fetcher=image_fetcher,
        )
    return StubIntentResolver()


async def get_whatsapp_intent_resolver(
    settings=Depends(get_settings),
    ai_log_repo=Depends(get_ai_log_repository),
    prompt_provider=Depends(get_whatsapp_prompt_provider),
) -> services.IntentResolver:
    # El parser de WhatsApp todavía no lee imágenes: no hay nada que bajar.
    return await _get_intent_resolver(settings, ai_log_repo, prompt_provider)


async def get_telegram_intent_resolver(
    settings=Depends(get_settings),
    ai_log_repo=Depends(get_ai_log_repository),
    prompt_provider=Depends(get_telegram_prompt_provider),
) -> services.IntentResolver:
    fetcher = TelegramImageFetcher(settings.TELEGRAM_BOT_TOKEN) if settings.TELEGRAM_BOT_TOKEN else None
    return await _get_intent_resolver(settings, ai_log_repo, prompt_provider, fetcher)


async def get_facebook_intent_resolver(
    settings=Depends(get_settings),
    ai_log_repo=Depends(get_ai_log_repository),
    prompt_provider=Depends(get_whatsapp_prompt_provider),  # Default to WhatsApp for now
) -> services.IntentResolver:
    return await _get_intent_resolver(settings, ai_log_repo, prompt_provider, HttpImageFetcher())


async def get_embedding_service(settings=Depends(get_settings)) -> services.EmbeddingService:
    return GeminiEmbeddingService(api_key=settings.GEMINI_API_KEY)


async def get_whatsapp_message_use_cases(
    message_repo=Depends(get_message_repository),
    user_repo=Depends(get_user_repository),
    messaging_service=Depends(get_whatsapp_messaging_service),
    intent_resolver=Depends(get_whatsapp_intent_resolver),
    product_repo=Depends(get_product_repository),
    order_repo=Depends(get_order_repository),
    embedding_service=Depends(get_embedding_service),
    recommendation_repo=Depends(get_recommendation_repository),
    practice_repo=Depends(get_practice_repository),
) -> MessageUseCases:
    return MessageUseCases(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging_service=messaging_service,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
        practice_repo=practice_repo,
    )


async def get_facebook_message_use_cases(
    message_repo: repositories.MessageRepository = Depends(get_message_repository),
    user_repo: repositories.UserRepository = Depends(get_user_repository),
    messaging_service: services.MessagingService = Depends(get_facebook_messaging_service),
    intent_resolver: services.IntentResolver = Depends(get_facebook_intent_resolver),
    product_repo: repositories.ProductRepository = Depends(get_product_repository),
    order_repo: repositories.OrderRepository = Depends(get_order_repository),
    embedding_service: services.EmbeddingService = Depends(get_embedding_service),
    recommendation_repo: repositories.RecommendationRepository = Depends(get_recommendation_repository),
    practice_repo: repositories.PracticeRepository = Depends(get_practice_repository),
) -> MessageUseCases:
    return MessageUseCases(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging_service=messaging_service,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
        practice_repo=practice_repo,
    )


async def get_telegram_message_use_cases(
    message_repo: repositories.MessageRepository = Depends(get_message_repository),
    user_repo: repositories.UserRepository = Depends(get_user_repository),
    messaging_service: services.MessagingService = Depends(get_telegram_messaging_service),
    intent_resolver: services.IntentResolver = Depends(get_telegram_intent_resolver),
    product_repo: repositories.ProductRepository = Depends(get_product_repository),
    order_repo: repositories.OrderRepository = Depends(get_order_repository),
    embedding_service: services.EmbeddingService = Depends(get_embedding_service),
    recommendation_repo: repositories.RecommendationRepository = Depends(get_recommendation_repository),
    practice_repo: repositories.PracticeRepository = Depends(get_practice_repository),
) -> MessageUseCases:
    return MessageUseCases(
        message_repo=message_repo,
        user_repo=user_repo,
        messaging_service=messaging_service,
        intent_resolver=intent_resolver,
        product_repo=product_repo,
        order_repo=order_repo,
        embedding_service=embedding_service,
        recommendation_repo=recommendation_repo,
        practice_repo=practice_repo,
    )


async def get_product_use_cases(
    product_repo=Depends(get_product_repository),
    embedding_service=Depends(get_embedding_service),
) -> ProductUseCases:
    return ProductUseCases(
        product_repo=product_repo,
        embedding_service=embedding_service,
    )
