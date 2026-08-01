"""Publica video en TikTok con la Content Posting API.

Dos modos, y la diferencia no es cosmética:

- `draft`: el video llega a tus borradores y lo publicas desde el móvil. Funciona sin
  auditoría de la app, y es el modo por defecto a propósito.
- `direct`: publica solo, pero TikTok exige haber auditado la app. Mientras no lo esté,
  la API sólo admite `SELF_ONLY` y el video sale en privado — que es exactamente el modo
  de fallo silencioso que hay que evitar: la llamada responde bien y nadie lo ve.

Se usa `FILE_UPLOAD` en vez de `PULL_FROM_URL` porque este último obliga a verificar la
propiedad del dominio ante TikTok, un trámite aparte que no aporta nada aquí.
"""

import logging
import math

import httpx

from app.domain.models.social_post import (
    MediaAsset,
    MediaVariant,
    Network,
    PublishResult,
    PublishStatus,
    SocialPost,
)
from app.domain.ports.social import SocialPublisherPort

from .oauth import OAuthError, RefreshTokenAuth

logger = logging.getLogger(__name__)

API_BASE = "https://open.tiktokapis.com/v2/post/publish"
UPLOAD_TIMEOUT = httpx.Timeout(900.0, connect=15.0)

MAX_CHUNK_BYTES = 64 * 1024 * 1024
MAX_VIDEO_BYTES = 4 * 1024**3

COMPLETE = "PUBLISH_COMPLETE"
FAILED_STATUS = "FAILED"


class TikTokPublisher(SocialPublisherPort):
    network = Network.TIKTOK
    accepted_media = (MediaVariant.VERTICAL,)
    requires_media = True
    max_media_bytes = MAX_VIDEO_BYTES

    def __init__(self, auth: RefreshTokenAuth, default_mode: str = "draft"):
        self.auth = auth
        self.default_mode = default_mode

    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        if media is None:
            return self._failed("TikTok necesita un archivo de video vertical")

        mode = post.option(self.network, "mode", self.default_mode)
        try:
            publish_id, upload_url = await self._init(post, media, mode)
            await self._upload(upload_url, media)
        except (OAuthError, httpx.HTTPError, RuntimeError, OSError) as exc:
            return self._failed(str(exc))

        # TikTok procesa después de recibir el archivo; el resultado real llega en `poll`.
        return PublishResult(network=self.network, status=PublishStatus.PENDING, remote_ref=publish_id)

    async def poll(self, remote_ref: str, media: MediaAsset | None = None) -> PublishResult:
        try:
            data = await self._call("status/fetch/", {"publish_id": remote_ref})
        except (OAuthError, httpx.HTTPError, RuntimeError) as exc:
            return self._failed(f"no se pudo consultar el estado: {exc}", remote_ref)

        status = data.get("status")
        if status == COMPLETE:
            return PublishResult(
                network=self.network,
                status=PublishStatus.PUBLISHED,
                remote_ref=remote_ref,
                remote_url="https://www.tiktok.com/",
            )
        if status == FAILED_STATUS:
            reason = data.get("fail_reason", "sin motivo")
            return self._failed(f"TikTok rechazó el video: {reason}", remote_ref)

        return PublishResult(network=self.network, status=PublishStatus.PENDING, remote_ref=remote_ref)

    async def _init(self, post: SocialPost, media: MediaAsset, mode: str) -> tuple[str, str]:
        size = media.size_bytes
        chunk_size = min(size, MAX_CHUNK_BYTES)

        payload: dict = {
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": chunk_size,
                "total_chunk_count": math.ceil(size / chunk_size),
            }
        }

        # El borrador no acepta `post_info`: el título y la privacidad los eliges tú en la
        # app al publicarlo.
        endpoint = "inbox/video/init/"
        if mode == "direct":
            endpoint = "video/init/"
            payload["post_info"] = {
                "title": post.body_for(self.network)[:2200],
                "privacy_level": post.option(self.network, "privacy_level", "SELF_ONLY"),
            }

        data = await self._call(endpoint, payload)
        publish_id, upload_url = data.get("publish_id"), data.get("upload_url")
        if not publish_id or not upload_url:
            raise RuntimeError(f"TikTok no devolvió sesión de subida: {data}")
        return publish_id, upload_url

    async def _upload(self, upload_url: str, media: MediaAsset) -> None:
        total = media.size_bytes
        chunk_size = min(total, MAX_CHUNK_BYTES)

        with media.path.open("rb") as handle:
            async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT) as client:
                for start in range(0, total, chunk_size):
                    end = min(start + chunk_size, total) - 1
                    handle.seek(start)
                    response = await client.put(
                        upload_url,
                        headers={
                            "Content-Range": f"bytes {start}-{end}/{total}",
                            "Content-Length": str(end - start + 1),
                            "Content-Type": "video/mp4",
                        },
                        content=handle.read(end - start + 1),
                    )
                    if response.is_error:
                        raise RuntimeError(
                            f"falló el trozo {start}-{end} [{response.status_code}]: {response.text[:200]}"
                        )

    async def _call(self, endpoint: str, payload: dict) -> dict:
        token = await self.auth.access_token()
        async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT) as client:
            response = await client.post(
                f"{API_BASE}/{endpoint}",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                json=payload,
            )

        try:
            body = response.json()
        except ValueError:
            raise RuntimeError(f"respuesta no-JSON [{response.status_code}]: {response.text[:200]}") from None

        # TikTok responde 200 con `error.code` distinto de "ok"; sin mirarlo el fallo
        # pasaría por éxito.
        error = body.get("error") or {}
        if error.get("code") not in (None, "ok"):
            raise RuntimeError(f"{error.get('code')}: {error.get('message', 'error desconocido')}")

        return body.get("data") or {}

    def _failed(self, error: str, remote_ref: str | None = None) -> PublishResult:
        return PublishResult(network=self.network, status=PublishStatus.FAILED, error=error, remote_ref=remote_ref)
