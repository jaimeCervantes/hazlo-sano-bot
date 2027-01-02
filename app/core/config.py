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
    # Cuidado con la letra: tiene que ser `lite`, no `live`. Los modelos Live solo hablan
    # bidiGenerateContent por WebSocket y devuelven 400 a `generate_content`, que es lo único que
    # usa este backend. Y como `GeminiIntentResolver.resolve` captura la excepción y degrada al
    # resolutor de palabras clave, equivocarse aquí no tira el bot: lo deja contestando peor, en
    # silencio. El default era `live` y solo funcionaba porque `.env` lo sobrescribía.
    GEMINI_MODEL: str = "gemini-3.1-flash-lite-preview"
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
    DEFAULT_PRODUCT_IMAGE_URL: str = (
        "https://hazlosano-telegram-catalogo-962754935342.northamerica-south1.run.app/logo.webp"
    )

    # --- Publicación multi-red (comando `publish`) ---
    # Todo vacío por defecto: una red sin credenciales se salta con un aviso en vez de
    # tumbar el comando, para poder ir activándolas de una en una.
    META_GRAPH_VERSION: str = "v24.0"

    INSTAGRAM_USER_ID: str = ""
    INSTAGRAM_ACCESS_TOKEN: str = ""
    """Suele ser el mismo token de Página. Si se deja vacío se reutiliza
    FACEBOOK_PAGE_ACCESS_TOKEN."""

    THREADS_USER_ID: str = ""
    THREADS_ACCESS_TOKEN: str = ""
    """Threads vive en graph.threads.net y emite su propio token: no sirve el de Página."""

    TELEGRAM_PUBLISH_CHAT_ID: str = ""
    WHATSAPP_PUBLISH_TO: str = ""
    WHATSAPP_PUBLISH_TEMPLATE: str = ""
    """Fuera de la ventana de 24 h, la Cloud API sólo admite plantillas preaprobadas.
    No se puede difundir texto libre, así que el copy del post no viaja tal cual."""

    WHATSAPP_PUBLISH_TEMPLATE_LANG: str = "es_MX"

    FACEBOOK_APP_ID: str = ""
    """Necesario para el Share Dialog del muro personal, que es el único destino sin API."""

    SOCIAL_MEDIA_PUBLIC_BASE_URL: str = ""
    """Base pública donde se sirven los archivos de media. Instagram, Threads y TikTok no
    aceptan bytes: descargan el archivo desde una URL."""

    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    YOUTUBE_REFRESH_TOKEN: str = ""
    """Ojo: una app de Google Cloud en modo *Testing* invalida el refresh token cada 7
    días. Hay que publicar la app o el comando se cae cada semana sin motivo aparente."""

    YOUTUBE_DEFAULT_PRIVACY: str = "private"
    """Arranca en privado a propósito: es más barato hacer público un video subido que
    retirar uno que salió antes de tiempo."""

    TIKTOK_CLIENT_KEY: str = ""
    TIKTOK_CLIENT_SECRET: str = ""
    TIKTOK_REFRESH_TOKEN: str = ""
    TIKTOK_DEFAULT_MODE: str = "draft"
    """`draft` manda el video a tus borradores y lo publicas desde el móvil; `direct`
    publica solo, pero exige que TikTok haya auditado la app."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings():
    return Settings()
