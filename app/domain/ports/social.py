from abc import ABC, abstractmethod
from pathlib import Path

from app.domain.models.social_post import (
    MediaAsset,
    MediaVariant,
    Network,
    PublishResult,
    SocialPost,
)


class SocialPublisherPort(ABC):
    """Publica un contenido en una red. Cada red es un adaptador; el caso de uso no
    conoce ninguna en concreto."""

    network: Network

    accepted_media: tuple[MediaVariant, ...] = ()
    """Variantes que acepta, en orden de preferencia. La primera disponible es la que se usa."""

    max_media_bytes: int | None = None
    """Tope real de la red. Telegram corta en 50 MB y WhatsApp en 16 MB, así que un video
    que YouTube traga sin parpadear rebota aquí. El dry-run lo comprueba antes de subir nada."""

    requires_public_url: bool = False
    """Si la red descarga el archivo desde una URL en vez de aceptar bytes."""

    requires_media: bool = False
    """Si no puede publicar solo texto."""

    depends_on: Network | None = None
    """Red cuya publicación necesita esta para existir.

    El muro personal comparte la publicación de la Página, así que no puede salir antes
    que ella. Declararlo aquí deja que el caso de uso ordene el fan-out en vez de que el
    adaptador adivine una URL.
    """

    @abstractmethod
    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        """Publica y devuelve el resultado.

        Las redes asíncronas devuelven `PENDING` con `remote_ref` en cuanto la subida
        arranca; quien decide si esperar es el caso de uso, no el adaptador.

        `upstream` sólo llega relleno si la red declara `depends_on`, y trae el resultado
        de esa red.
        """

    async def poll(self, remote_ref: str, media: MediaAsset | None = None) -> PublishResult:
        """Consulta el estado de una publicación `PENDING`.

        Solo la implementan las redes asíncronas. El caso de uso únicamente llama aquí
        cuando `publish` devolvió `PENDING`, así que las síncronas nunca llegan.

        `media` llega porque reanudar no siempre es sólo preguntar: una subida
        interrumpida a YouTube necesita el archivo para mandar los bytes que faltan.
        Las redes que sólo consultan un contenedor lo ignoran.
        """
        raise NotImplementedError(f"{self.network.value} publica de forma síncrona: no hay nada que consultar")


class MediaHostPort(ABC):
    """Expone un archivo local en una URL pública.

    Existe porque Instagram, Threads y TikTok no aceptan bytes: le pasan la URL a sus
    servidores para que descarguen el archivo. Sin esto no hay forma de publicar en ellas.
    """

    @abstractmethod
    async def public_url(self, path: Path) -> str:
        """Sube el archivo si hace falta y devuelve una URL accesible desde internet."""
