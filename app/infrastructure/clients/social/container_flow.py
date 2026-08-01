"""Flujo de publicación en dos pasos de Meta, compartido por Instagram y Threads.

Ambas piden crear primero un *contenedor* con la media y publicarlo después. La parte
delicada no son los endpoints sino cuándo se devuelve PENDING: el video se procesa de
forma asíncrona y perder el id del contenedor obliga a volver a subir el archivo. Esa
regla vive aquí una sola vez para que no derive entre las dos redes.
"""

import logging
from abc import abstractmethod
from typing import Any

from app.domain.models.social_post import MediaAsset, PublishResult, PublishStatus, SocialPost
from app.domain.ports.social import SocialPublisherPort

from .meta_graph import MetaGraphClient, MetaGraphError

logger = logging.getLogger(__name__)

FINISHED = "FINISHED"
TERMINAL_FAILURES = ("ERROR", "EXPIRED")


class MetaContainerPublisher(SocialPublisherPort):
    container_endpoint: str
    """Sufijo para crear el contenedor: `media` en Instagram, `threads` en Threads."""

    publish_endpoint: str
    status_field: str = "status_code"
    permalink_field: str = "permalink"

    def __init__(self, client: MetaGraphClient, user_id: str):
        self.client = client
        self.user_id = user_id

    @abstractmethod
    def _container_data(self, post: SocialPost, media: MediaAsset | None) -> dict[str, Any]:
        """Payload de creación del contenedor. Es lo único que difiere de verdad."""

    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        if self.requires_media and media is None:
            return self._failed(f"{self.network.value} no admite publicaciones sin media")
        if media is not None and self.requires_public_url and not media.public_url:
            return self._failed(f"{self.network.value} descarga el archivo desde una URL pública y no llegó ninguna")

        try:
            data = self._container_data(post, media)
            container_id = (await self.client.post(f"{self.user_id}/{self.container_endpoint}", data=data))["id"]
        except (MetaGraphError, KeyError) as exc:
            return self._failed(f"no se pudo crear el contenedor: {exc}")

        if media is not None and media.is_video:
            return PublishResult(network=self.network, status=PublishStatus.PENDING, remote_ref=container_id)

        # Texto e imagen suelen estar listos al instante. Si no lo están, se devuelve
        # PENDING con el contenedor en vez de FAILED: el archivo ya viajó y descartarlo
        # obligaría a subirlo otra vez.
        return await self._publish_container(container_id, fallback_to_pending=True)

    async def poll(self, remote_ref: str, media: MediaAsset | None = None) -> PublishResult:
        try:
            status = await self.client.get(remote_ref, params={"fields": self.status_field})
        except MetaGraphError as exc:
            return self._failed(f"no se pudo consultar el contenedor {remote_ref}: {exc}", remote_ref)

        code = status.get(self.status_field)
        if code == FINISHED:
            return await self._publish_container(remote_ref)
        if code in TERMINAL_FAILURES:
            return self._failed(f"{self.network.value} rechazó el contenedor ({code})", remote_ref)

        return PublishResult(network=self.network, status=PublishStatus.PENDING, remote_ref=remote_ref)

    async def _publish_container(self, container_id: str, fallback_to_pending: bool = False) -> PublishResult:
        try:
            body = await self.client.post(f"{self.user_id}/{self.publish_endpoint}", data={"creation_id": container_id})
            media_id = body["id"]
        except (MetaGraphError, KeyError) as exc:
            if fallback_to_pending:
                logger.info("Contenedor %s aún no publicable, se reintentará: %s", container_id, exc)
                return PublishResult(network=self.network, status=PublishStatus.PENDING, remote_ref=container_id)
            return self._failed(f"no se pudo publicar el contenedor {container_id}: {exc}", container_id)

        return PublishResult(
            network=self.network,
            status=PublishStatus.PUBLISHED,
            remote_ref=media_id,
            remote_url=await self._permalink(media_id),
        )

    async def _permalink(self, media_id: str) -> str | None:
        # Cosmético: si falla, la publicación ya salió y no se degrada por esto.
        try:
            body = await self.client.get(media_id, params={"fields": self.permalink_field})
            return body.get(self.permalink_field)
        except MetaGraphError as exc:
            logger.warning("No se pudo leer el permalink de %s: %s", media_id, exc)
            return None

    def _failed(self, error: str, remote_ref: str | None = None) -> PublishResult:
        return PublishResult(network=self.network, status=PublishStatus.FAILED, error=error, remote_ref=remote_ref)
