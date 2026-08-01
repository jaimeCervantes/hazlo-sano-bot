from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class Network(StrEnum):
    FACEBOOK_PAGE = "facebook_page"
    FACEBOOK_PERSONAL = "facebook_personal"
    INSTAGRAM = "instagram"
    THREADS = "threads"
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"


class MediaVariant(StrEnum):
    """Formatos del mismo contenido. Un solo archivo no sirve para todas las redes:
    Reels, Shorts y TikTok piden 9:16; YouTube principal, 16:9."""

    VERTICAL = "vertical"
    HORIZONTAL = "horizontal"
    IMAGE = "image"


class PublishStatus(StrEnum):
    PENDING = "pending"
    """La subida arrancó y el remoto sigue procesando. Guarda `remote_ref`: es lo que
    permite reanudar la consulta sin volver a transferir el archivo."""

    PUBLISHED = "published"
    FAILED = "failed"

    MANUAL_CONFIRMATION = "manual_confirmation"
    """El Share Dialog quedó abierto y espera un click humano. No podemos saber desde aquí
    si se confirmó, así que nunca se marca como publicado por su cuenta."""

    SKIPPED = "skipped"


class MediaAsset(BaseModel):
    variant: MediaVariant
    path: Path
    public_url: str | None = None
    """Instagram, Threads y TikTok no aceptan bytes: descargan el archivo desde una URL.
    Se rellena una sola vez por variante y se reutiliza entre redes."""

    @property
    def size_bytes(self) -> int:
        return self.path.stat().st_size

    @property
    def is_video(self) -> bool:
        return self.variant in (MediaVariant.VERTICAL, MediaVariant.HORIZONTAL)


class SocialPost(BaseModel):
    id: str
    """El identificador del frontmatter. Es la clave de idempotencia en el ledger."""

    body: str
    targets: list[Network]
    media: dict[MediaVariant, MediaAsset] = Field(default_factory=dict)
    overrides: dict[Network, dict[str, Any]] = Field(default_factory=dict)

    content_hash: str = ""
    """Huella del archivo de origen. Permite avisar de que el contenido cambió después de
    publicarse, en vez de saltarlo en silencio por tener el mismo `id`."""

    def body_for(self, network: Network) -> str:
        """El copy de la red, o el del cuerpo si no lo sobreescribe.

        Una sola cadena para todas las redes se nota: Instagram quiere hashtags y
        WhatsApp otro tono. Por eso cada red puede traer el suyo.
        """
        return self.overrides.get(network, {}).get("body", self.body)

    def option(self, network: Network, key: str, default: Any = None) -> Any:
        """Lee un ajuste específico de la red (título de YouTube, plantilla de WhatsApp,
        modo de TikTok...) desde sus overrides."""
        return self.overrides.get(network, {}).get(key, default)

    def pick_media(self, accepted: tuple[MediaVariant, ...]) -> MediaAsset | None:
        """Primera variante disponible en el orden de preferencia que declara el adaptador."""
        for variant in accepted:
            if asset := self.media.get(variant):
                return asset
        return None


class PublishResult(BaseModel):
    network: Network
    status: PublishStatus
    remote_ref: str | None = None
    """Container de Meta, sesión de subida de YouTube, publish_id de TikTok. Se persiste
    en cuanto la subida arranca, no cuando termina."""

    remote_url: str | None = None
    error: str | None = None

    @property
    def is_terminal(self) -> bool:
        """Si ya no hay nada que consultar. `PENDING` es el único estado que se reanuda."""
        return self.status is not PublishStatus.PENDING
