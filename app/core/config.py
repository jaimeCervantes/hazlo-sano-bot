from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

class Settings(BaseSettings):
    PROJECT_NAME: str = "WhatsApp Bot"
    API_V1_STR: str = "/api/v1"
    
    # Validation Token for Webhook
    WHATSAPP_VERIFY_TOKEN: str
    WHATSAPP_API_TOKEN: str
    WHATSAPP_PHONE_NUMBER_ID: str
    GEMINI_API_KEY: str
    PORT: int = 8000
    
    # Database
    DATABASE_URL: str
    DATABASE_SSL_REQUIRED: bool = True
    
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

@lru_cache
def get_settings():
    return Settings()
