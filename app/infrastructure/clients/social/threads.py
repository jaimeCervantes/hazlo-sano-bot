from typing import Any

from app.domain.models.social_post import MediaAsset, MediaVariant, Network, SocialPost

from .container_flow import MetaContainerPublisher


class ThreadsPublisher(MetaContainerPublisher):
    """Publica en Threads.

    Funciona con la cuenta normal, sin conversión a Creator, y es la única red de Meta
    que admite publicación de sólo texto en este flujo. Vive en graph.threads.net y emite
    su propio token: el de Página no sirve aquí.
    """

    network = Network.THREADS
    accepted_media = (MediaVariant.IMAGE, MediaVariant.VERTICAL)
    requires_public_url = True
    requires_media = False

    container_endpoint = "threads"
    publish_endpoint = "threads_publish"
    status_field = "status"
    permalink_field = "permalink"

    def _container_data(self, post: SocialPost, media: MediaAsset | None) -> dict[str, Any]:
        data: dict[str, Any] = {"text": post.body_for(self.network)}
        if media is None:
            return data | {"media_type": "TEXT"}
        if media.is_video:
            return data | {"media_type": "VIDEO", "video_url": media.public_url}
        return data | {"media_type": "IMAGE", "image_url": media.public_url}
