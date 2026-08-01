"""Construye los adaptadores disponibles a partir de la configuración.

Una red sin credenciales simplemente no se construye, y el caso de uso la reporta como
BLOCKED con motivo. Así se pueden ir activando de una en una sin que falte una variable
tumbe el comando entero.
"""

from app.core.config import Settings
from app.domain.models.social_post import Network
from app.domain.ports.social import SocialPublisherPort

from .facebook_page import FacebookPagePublisher
from .facebook_personal import FacebookPersonalPublisher
from .instagram import InstagramPublisher
from .meta_graph import MetaGraphClient
from .oauth import google_auth, tiktok_auth
from .telegram import TelegramPublisher
from .threads import ThreadsPublisher
from .tiktok import TikTokPublisher
from .whatsapp_cloud import WhatsAppCloudPublisher
from .youtube import YouTubePublisher

THREADS_BASE_URL = "https://graph.threads.net"
THREADS_API_VERSION = "v1.0"
"""Threads no sigue el versionado de Graph ni acepta el token de Página."""


def build_publishers(settings: Settings, *, open_browser: bool = True) -> dict[Network, SocialPublisherPort]:
    publishers: dict[Network, SocialPublisherPort] = {}
    page_token = settings.FACEBOOK_PAGE_ACCESS_TOKEN

    if page_token and settings.FACEBOOK_PAGE_ID:
        publishers[Network.FACEBOOK_PAGE] = FacebookPagePublisher(
            MetaGraphClient(page_token, settings.META_GRAPH_VERSION), settings.FACEBOOK_PAGE_ID
        )

    # El token de Instagram suele ser el mismo de la Página, así que se hereda para no
    # duplicar una variable que casi siempre vale lo mismo.
    instagram_token = settings.INSTAGRAM_ACCESS_TOKEN or page_token
    if instagram_token and settings.INSTAGRAM_USER_ID:
        publishers[Network.INSTAGRAM] = InstagramPublisher(
            MetaGraphClient(instagram_token, settings.META_GRAPH_VERSION), settings.INSTAGRAM_USER_ID
        )

    if settings.THREADS_ACCESS_TOKEN and settings.THREADS_USER_ID:
        publishers[Network.THREADS] = ThreadsPublisher(
            MetaGraphClient(settings.THREADS_ACCESS_TOKEN, THREADS_API_VERSION, base_url=THREADS_BASE_URL),
            settings.THREADS_USER_ID,
        )

    if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_PUBLISH_CHAT_ID:
        publishers[Network.TELEGRAM] = TelegramPublisher(settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_PUBLISH_CHAT_ID)

    if settings.WHATSAPP_API_TOKEN and settings.WHATSAPP_PUBLISH_TO:
        publishers[Network.WHATSAPP] = WhatsAppCloudPublisher(
            api_token=settings.WHATSAPP_API_TOKEN,
            phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
            recipient=settings.WHATSAPP_PUBLISH_TO,
            template=settings.WHATSAPP_PUBLISH_TEMPLATE,
            language=settings.WHATSAPP_PUBLISH_TEMPLATE_LANG,
        )

    if settings.FACEBOOK_APP_ID:
        publishers[Network.FACEBOOK_PERSONAL] = FacebookPersonalPublisher(
            settings.FACEBOOK_APP_ID, open_browser=open_browser
        )

    if settings.YOUTUBE_CLIENT_ID and settings.YOUTUBE_REFRESH_TOKEN:
        publishers[Network.YOUTUBE] = YouTubePublisher(
            google_auth(settings.YOUTUBE_CLIENT_ID, settings.YOUTUBE_CLIENT_SECRET, settings.YOUTUBE_REFRESH_TOKEN),
            default_privacy=settings.YOUTUBE_DEFAULT_PRIVACY,
        )

    if settings.TIKTOK_CLIENT_KEY and settings.TIKTOK_REFRESH_TOKEN:
        publishers[Network.TIKTOK] = TikTokPublisher(
            tiktok_auth(settings.TIKTOK_CLIENT_KEY, settings.TIKTOK_CLIENT_SECRET, settings.TIKTOK_REFRESH_TOKEN),
            default_mode=settings.TIKTOK_DEFAULT_MODE,
        )

    return publishers
