import logging
import urllib.parse
import webbrowser

from app.domain.models.social_post import (
    MediaAsset,
    Network,
    PublishResult,
    PublishStatus,
    SocialPost,
)
from app.domain.ports.social import SocialPublisherPort

logger = logging.getLogger(__name__)

SHARE_DIALOG_URL = "https://www.facebook.com/dialog/share"


class FacebookPersonalPublisher(SocialPublisherPort):
    """Deja lista la publicación en el muro personal, a un click.

    El muro personal es el único destino de toda la lista sin API: Meta eliminó
    `publish_actions` en abril de 2018 (Graph API v3.0) y nunca lo reemplazó. Ninguna
    herramienta legítima publica ahí, porque no se puede.

    Se usa el Share Dialog oficial en lugar de automatizar el navegador. Exige un click
    humano por diseño, pero está soportado, no incumple los términos y no arriesga la
    cuenta. Automatizarlo con Playwright ahorraría ese click a cambio de romperse con cada
    cambio de DOM y poner en juego el único perfil que no se recupera.

    Por eso nunca reporta PUBLISHED: desde aquí no hay forma de saber si confirmaste.
    """

    network = Network.FACEBOOK_PERSONAL
    requires_media = False
    depends_on = Network.FACEBOOK_PAGE

    def __init__(self, app_id: str, open_browser: bool = True):
        self.app_id = app_id
        self.open_browser = open_browser

    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        share_url = post.option(self.network, "share_url") or (upstream.remote_url if upstream else None)
        if not share_url:
            return PublishResult(
                network=self.network,
                status=PublishStatus.FAILED,
                error=(
                    "no hay nada que compartir: se comparte la publicación de la Página, así que "
                    "`facebook_page` debe estar en `targets` y haber salido bien "
                    "(o define `overrides.facebook_personal.share_url`)"
                ),
            )

        if not self.app_id:
            return PublishResult(
                network=self.network,
                status=PublishStatus.FAILED,
                error="falta FACEBOOK_APP_ID, que el Share Dialog exige",
            )

        dialog_url = f"{SHARE_DIALOG_URL}?{urllib.parse.urlencode({'app_id': self.app_id, 'href': share_url, 'display': 'page'})}"

        if self.open_browser:
            webbrowser.open(dialog_url)

        return PublishResult(
            network=self.network,
            status=PublishStatus.MANUAL_CONFIRMATION,
            remote_ref=share_url,
            remote_url=dialog_url,
        )
