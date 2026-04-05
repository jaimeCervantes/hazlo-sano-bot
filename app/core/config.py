from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "WhatsApp Bot"
    API_V1_STR: str = "/api/v1"

    # Validation Token for Webhook
    WHATSAPP_VERIFY_TOKEN: str
    WHATSAPP_API_TOKEN: str
    WHATSAPP_PHONE_NUMBER_ID: str
    # Facebook tokens
    FACEBOOK_VERIFY_TOKEN: str = "my_secret_token"
    FACEBOOK_PAGE_ACCESS_TOKEN: str = ""
    FACEBOOK_PAGE_ID: str = ""
    FACEBOOK_APP_SECRET: str = ""
    TELEGRAM_BOT_TOKEN: str = ""

    GEMINI_API_KEY: str
    GEMINI_MODEL: str = "gemini-3.1-flash-live-preview"
    PORT: int = 8000

    # Recommendation semantic search and nearest
    RECOMMENDATION_RADIUS_KM: int = 10
    RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD: float = 0.3
    RECOMMENDATION_POOL_SIZE: int = 20
    RECOMMENDATION_FINAL_LIMIT: int = 3
    LAST_MESSAGES_DEPTH: int = 3
    SELLER_MEMBERSHIP_BOOST: float = 0.15
    SELLER_ADS_BOOST: float = 0.10

    # Database
    DATABASE_URL: str
    DATABASE_SSL_REQUIRED: bool = True

    # System instructions
    WHATSAPP_SYSTEM_INSTRUCTIONS_NAME: str = "whatsapp"
    TELEGRAM_SYSTEM_INSTRUCTIONS_NAME: str = "telegram"
    PRODUCT_URL_MESSAGE: str = "Hola, vi tu producto en Hazlo Sano, ¿me puedes dar informes?"
    DEFAULT_PRODUCT_IMAGE_URL: str = "https://hazlosano-telegram-catalogo-962754935342.northamerica-south1.run.app/logo.webp"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")



@lru_cache
def get_settings():
    return Settings()
