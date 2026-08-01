import logging

from app.domain.models.social_post import (
    MediaAsset,
    MediaVariant,
    Network,
    PublishResult,
    PublishStatus,
    SocialPost,
)
from app.domain.ports.social import SocialPublisherPort

from .meta_graph import MetaGraphClient, MetaGraphError

logger = logging.getLogger(__name__)


class FacebookPagePublisher(SocialPublisherPort):
    """Publica en la Página de Facebook.

    Es el único destino de Meta que acepta los bytes del archivo: Instagram y Threads
    obligan a exponerlo antes en una URL pública. Por eso este adaptador funciona sin
    hosting y conviene activarlo primero.
    """

    network = Network.FACEBOOK_PAGE
    accepted_media = (MediaVariant.HORIZONTAL, MediaVariant.IMAGE, MediaVariant.VERTICAL)
    requires_media = False

    def __init__(self, client: MetaGraphClient, page_id: str):
        self.client = client
        self.page_id = page_id

    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        caption = post.body_for(self.network)
        try:
            if media is None:
                body = await self.client.post(f"{self.page_id}/feed", data={"message": caption})
            elif media.is_video:
                body = await self._upload(f"{self.page_id}/videos", media, {"description": caption})
            else:
                body = await self._upload(f"{self.page_id}/photos", media, {"message": caption})
        except (MetaGraphError, OSError) as exc:
            return PublishResult(network=self.network, status=PublishStatus.FAILED, error=str(exc))

        # `/photos` devuelve el id de la foto y aparte el del post; el que abre la
        # publicación en el feed es `post_id`.
        remote_ref = body.get("post_id") or body.get("id")
        return PublishResult(
            network=self.network,
            status=PublishStatus.PUBLISHED,
            remote_ref=remote_ref,
            remote_url=f"https://www.facebook.com/{remote_ref}" if remote_ref else None,
        )

    async def _upload(self, path: str, media: MediaAsset, data: dict[str, str]) -> dict:
        with media.path.open("rb") as handle:
            return await self.client.post(path, data=data, files={"source": (media.path.name, handle)})
