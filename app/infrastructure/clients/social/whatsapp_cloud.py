import logging
from typing import Any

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

logger = logging.getLogger(__name__)

WHATSAPP_MEDIA_LIMIT = 16 * 1024 * 1024

DEFAULT_TIMEOUT = httpx.Timeout(60.0, connect=10.0)


class WhatsAppCloudPublisher(SocialPublisherPort):
    """Difunde el aviso por la Cloud API oficial.

    Envía una plantilla preaprobada, no el copy del post. No es una limitación del código:
    fuera de la ventana de 24 h desde el último mensaje del cliente, Meta sólo admite
    plantillas de marketing aprobadas y cobra por conversación. Mandar texto libre
    simplemente falla.

    Se mantiene la API oficial en lugar de whatsapp-web.js o Baileys porque este número es
    el del negocio: cambiar a una librería no oficial pondría en riesgo la línea a cambio
    de poder mandar texto arbitrario.
    """

    network = Network.WHATSAPP
    accepted_media = (MediaVariant.IMAGE,)
    requires_media = False
    requires_public_url = True
    max_media_bytes = WHATSAPP_MEDIA_LIMIT

    def __init__(self, api_token: str, phone_number_id: str, recipient: str, template: str, language: str):
        self.api_url = f"https://graph.facebook.com/v24.0/{phone_number_id}/messages"
        self.headers = {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}
        self.recipient = recipient
        self.template = template
        self.language = language

    async def publish(
        self, post: SocialPost, media: MediaAsset | None, upstream: PublishResult | None = None
    ) -> PublishResult:
        template_name = post.option(self.network, "template", self.template)
        if not template_name:
            return self._failed(
                "falta la plantilla aprobada: la Cloud API no admite texto libre hacia clientes "
                "(define `overrides.whatsapp.template` o WHATSAPP_PUBLISH_TEMPLATE)"
            )

        payload = {
            "messaging_product": "whatsapp",
            "to": self.recipient,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": post.option(self.network, "language", self.language)},
                "components": self._components(post, media),
            },
        }

        try:
            async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
                response = await client.post(self.api_url, headers=self.headers, json=payload)
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            return self._failed(str(exc))

        if error := body.get("error"):
            return self._failed(error.get("message", "error desconocido de la Cloud API"))

        message_id = next((m.get("id") for m in body.get("messages", [])), None)
        return PublishResult(network=self.network, status=PublishStatus.PUBLISHED, remote_ref=message_id)

    def _components(self, post: SocialPost, media: MediaAsset | None) -> list[dict[str, Any]]:
        components: list[dict[str, Any]] = []

        # La cabecera con imagen sólo se manda si la plantilla aprobada la declara; si no,
        # Meta rechaza el envío entero por componentes que no encajan.
        if media is not None and media.public_url and post.option(self.network, "header_image", True):
            components.append(
                {"type": "header", "parameters": [{"type": "image", "image": {"link": media.public_url}}]}
            )

        if params := post.option(self.network, "params", []):
            components.append({"type": "body", "parameters": [{"type": "text", "text": str(p)} for p in params]})

        return components

    def _failed(self, error: str) -> PublishResult:
        return PublishResult(network=self.network, status=PublishStatus.FAILED, error=error)
