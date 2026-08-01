"""Sube video a YouTube con la Data API v3.

Usa subida reanudable, que es la única forma honesta de cumplir la promesa del ledger: si
la conexión se corta con 200 MB ya transferidos, `poll` pregunta a Google cuánto recibió
y manda sólo lo que falta.

Cuota: `videos.insert` cuesta 1.600 unidades sobre las 10.000 diarias por defecto, o sea
unas 6 subidas al día. De sobra para publicar a diario, pero conviene saberlo antes de
programar una campaña.

Los Shorts no tienen endpoint propio: un vertical de tres minutos o menos lo clasifica
YouTube por su cuenta.
"""

import logging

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

UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
UPLOAD_TIMEOUT = httpx.Timeout(900.0, connect=15.0)
RESUME_INCOMPLETE = 308
TITLE_MAX_LENGTH = 100


def resume_offset(range_header: str) -> int:
    """Primer byte que Google todavía no tiene, a partir de la cabecera `Range`.

    Google contesta `bytes=0-N` con N **inclusive**, así que el siguiente byte es N+1.
    Equivocarse aquí no da error: sube el video desplazado un byte y lo corrompe en
    silencio. Ausencia de cabecera significa que no llegó nada.
    """
    if "-" not in range_header:
        return 0
    return int(range_header.rsplit("-", 1)[-1]) + 1


class YouTubePublisher(SocialPublisherPort):
    network = Network.YOUTUBE
    accepted_media = (MediaVariant.HORIZONTAL, MediaVariant.VERTICAL)
    requires_media = True

    def __init__(self, auth: RefreshTokenAuth, default_privacy: str = "private"):
        self.auth = auth
        self.default_privacy = default_privacy

    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        if media is None:
            return self._failed("YouTube necesita un archivo de video")

        try:
            session_url = await self._open_session(post, media)
        except (OAuthError, httpx.HTTPError, RuntimeError) as exc:
            return self._failed(str(exc))

        return await self._transfer(session_url, media, offset=0)

    async def poll(self, remote_ref: str, media: MediaAsset | None = None) -> PublishResult:
        """Reanuda una subida a medias. `remote_ref` es la URL de sesión."""
        try:
            token = await self.auth.access_token()
            async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT) as client:
                probe = await client.put(
                    remote_ref, headers={"Authorization": f"Bearer {token}", "Content-Range": "bytes */*"}
                )
        except (OAuthError, httpx.HTTPError) as exc:
            return self._failed(f"no se pudo consultar la subida: {exc}", remote_ref)

        if probe.status_code in (200, 201):
            return self._published(probe.json())

        if probe.status_code != RESUME_INCOMPLETE:
            return self._failed(
                f"la sesión de subida caducó [{probe.status_code}]: hay que subir el video de nuevo", remote_ref
            )

        if media is None:
            return self._failed("hace falta el archivo original para reanudar la subida", remote_ref)

        offset = resume_offset(probe.headers.get("Range", ""))
        logger.info("Reanudando subida a YouTube desde el byte %s de %s", offset, media.size_bytes)

        return await self._transfer(remote_ref, media, offset=offset)

    async def _open_session(self, post: SocialPost, media: MediaAsset) -> str:
        token = await self.auth.access_token()
        body = post.body_for(self.network)

        async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT) as client:
            response = await client.post(
                UPLOAD_URL,
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Upload-Content-Length": str(media.size_bytes),
                    "X-Upload-Content-Type": "video/*",
                },
                json={
                    "snippet": {
                        "title": self._title(post, body),
                        "description": post.option(self.network, "description", body),
                        "tags": post.option(self.network, "tags", []),
                    },
                    "status": {"privacyStatus": post.option(self.network, "privacy", self.default_privacy)},
                },
            )

        if response.is_error or "Location" not in response.headers:
            raise RuntimeError(f"YouTube rechazó la sesión de subida [{response.status_code}]: {response.text[:200]}")

        return response.headers["Location"]

    def _title(self, post: SocialPost, body: str) -> str:
        # Un título vacío hace que Google rechace la subida entera, así que hay dos
        # respaldos antes de fallar por un campo olvidado en el frontmatter.
        explicit = post.option(self.network, "title")
        fallback = body.splitlines()[0] if body.strip() else post.id
        return (explicit or fallback)[:TITLE_MAX_LENGTH]

    async def _transfer(self, session_url: str, media: MediaAsset, offset: int) -> PublishResult:
        total = media.size_bytes
        try:
            token = await self.auth.access_token()
            with media.path.open("rb") as handle:
                handle.seek(offset)
                async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT) as client:
                    response = await client.put(
                        session_url,
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Content-Length": str(total - offset),
                            "Content-Range": f"bytes {offset}-{total - 1}/{total}",
                        },
                        content=handle,
                    )
        except (OAuthError, httpx.HTTPError, OSError) as exc:
            # La sesión sigue viva: se devuelve PENDING para reanudar, en vez de tirar a
            # la basura todo lo que ya se transfirió.
            logger.warning("Subida a YouTube interrumpida, se podrá reanudar: %s", exc)
            return PublishResult(
                network=self.network, status=PublishStatus.PENDING, remote_ref=session_url, error=str(exc)
            )

        if response.status_code == RESUME_INCOMPLETE:
            return PublishResult(network=self.network, status=PublishStatus.PENDING, remote_ref=session_url)
        if response.is_error:
            return self._failed(f"YouTube rechazó el video [{response.status_code}]: {response.text[:200]}")

        return self._published(response.json())

    def _published(self, body: dict) -> PublishResult:
        video_id = body.get("id")
        return PublishResult(
            network=self.network,
            status=PublishStatus.PUBLISHED,
            remote_ref=video_id,
            remote_url=f"https://youtu.be/{video_id}" if video_id else None,
        )

    def _failed(self, error: str, remote_ref: str | None = None) -> PublishResult:
        return PublishResult(network=self.network, status=PublishStatus.FAILED, error=error, remote_ref=remote_ref)
