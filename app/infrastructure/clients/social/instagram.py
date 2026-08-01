from typing import Any

from app.domain.models.social_post import MediaAsset, MediaVariant, Network, SocialPost

from .container_flow import MetaContainerPublisher

GIGABYTE = 1024**3


class InstagramPublisher(MetaContainerPublisher):
    """Publica en Instagram.

    Sirve igual a la cuenta de negocio y a una personal convertida a Creator: la API es
    la misma y sólo cambia el id. Lo que no admite es una cuenta personal sin convertir,
    y ese es el único motivo de la conversión.

    Prefiere el vertical cuando existe: publicado como Reel alcanza bastante más que una
    imagen de feed.
    """

    network = Network.INSTAGRAM
    accepted_media = (MediaVariant.VERTICAL, MediaVariant.IMAGE)
    requires_public_url = True
    requires_media = True
    max_media_bytes = GIGABYTE

    container_endpoint = "media"
    publish_endpoint = "media_publish"

    def _container_data(self, post: SocialPost, media: MediaAsset | None) -> dict[str, Any]:
        data: dict[str, Any] = {"caption": post.body_for(self.network)}
        if media is not None and media.is_video:
            return data | {"media_type": "REELS", "video_url": media.public_url}
        return data | {"image_url": media.public_url if media else None}
