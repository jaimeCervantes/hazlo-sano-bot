"""Publica un contenido en varias redes a la vez.

La regla que manda sobre todas: **el fallo de una red nunca aborta las demás**. Publicar
en ocho sitios son ocho llamadas independientes que fallan por separado, así que cada una
guarda su propio resultado y se reintenta sola.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.models.social_post import (
    MediaAsset,
    Network,
    PublishResult,
    PublishStatus,
    SocialPost,
)
from app.domain.ports.repositories import SocialPostRepository
from app.domain.ports.social import MediaHostPort, SocialPublisherPort

logger = logging.getLogger(__name__)


class Action(StrEnum):
    PUBLISH = "publish"
    RESUME = "resume"
    """Había un contenedor a medias: se consulta su estado en vez de volver a subir."""

    SKIP = "skip"
    BLOCKED = "blocked"
    """No se intenta porque ya se sabe que fallaría: falta media, excede el tope de la red,
    no hay credenciales. Detectarlo antes de la llamada es lo que hace útil el dry-run."""


@dataclass
class PlannedDelivery:
    network: Network
    action: Action
    body: str
    media: MediaAsset | None = None
    problem: str | None = None
    result: PublishResult | None = None

    @property
    def will_run(self) -> bool:
        return self.action in (Action.PUBLISH, Action.RESUME)


@dataclass
class PublishReport:
    post_id: str
    deliveries: list[PlannedDelivery] = field(default_factory=list)

    @property
    def failed(self) -> list[PlannedDelivery]:
        return [d for d in self.deliveries if d.result and d.result.status is PublishStatus.FAILED]

    @property
    def pending(self) -> list[PlannedDelivery]:
        return [d for d in self.deliveries if d.result and d.result.status is PublishStatus.PENDING]

    @property
    def blocked(self) -> list[PlannedDelivery]:
        return [d for d in self.deliveries if d.action is Action.BLOCKED]

    @property
    def ok(self) -> bool:
        return not self.failed and not self.blocked


class PublishPostUseCase:
    def __init__(
        self,
        publishers: dict[Network, SocialPublisherPort],
        repository: SocialPostRepository,
        media_host: MediaHostPort,
    ):
        self.publishers = publishers
        self.repository = repository
        self.media_host = media_host

    async def plan(
        self,
        post: SocialPost,
        *,
        only: set[Network] | None = None,
        force: bool = False,
        resolve_media: bool = True,
    ) -> PublishReport:
        """Decide qué haría cada red, sin publicar nada.

        Es la misma lógica que usa `execute`, por lo que el dry-run no puede divergir de
        lo que ocurre de verdad.
        """
        previous = await self.repository.get_deliveries(post.id)
        report = PublishReport(post_id=post.id)

        for network in post.targets:
            if only and network not in only:
                continue
            report.deliveries.append(await self._plan_one(post, network, previous.get(network), force, resolve_media))

        return report

    async def execute(
        self, post: SocialPost, *, only: set[Network] | None = None, force: bool = False
    ) -> PublishReport:
        report = await self.plan(post, only=only, force=force)
        await self.repository.ensure_post(post.id, post.content_hash)

        # Dos oleadas: primero las redes independientes, después las que comparten lo que
        # otra acaba de publicar. El muro personal no puede salir antes que la Página.
        runnable = [d for d in report.deliveries if d.will_run]
        independent = [d for d in runnable if self.publishers[d.network].depends_on is None]
        dependent = [d for d in runnable if self.publishers[d.network].depends_on is not None]

        results: dict[Network, PublishResult] = {}
        for wave in (independent, dependent):
            if wave:
                results |= await self._run_wave(post, wave, results)

        for delivery in report.deliveries:
            if delivery.action is Action.BLOCKED:
                delivery.result = PublishResult(
                    network=delivery.network, status=PublishStatus.FAILED, error=delivery.problem
                )
                await self.repository.record_delivery(post.id, delivery.result)

        return report

    async def _run_wave(
        self, post: SocialPost, wave: list[PlannedDelivery], done: dict[Network, PublishResult]
    ) -> dict[Network, PublishResult]:
        outcomes = await asyncio.gather(
            *(self._deliver(post, d, done) for d in wave),
            return_exceptions=True,
        )

        results: dict[Network, PublishResult] = {}
        for delivery, outcome in zip(wave, outcomes, strict=True):
            if isinstance(outcome, BaseException):
                # Un adaptador que revienta es un bug nuestro, no un fallo de la red. Aun
                # así se degrada a resultado: lo que no puede pasar es que tumbe el resto.
                logger.exception("El adaptador de %s lanzó una excepción", delivery.network, exc_info=outcome)
                outcome = PublishResult(
                    network=delivery.network, status=PublishStatus.FAILED, error=f"error interno: {outcome}"
                )

            delivery.result = outcome
            results[delivery.network] = outcome
            await self.repository.record_delivery(post.id, outcome)

        return results

    async def _deliver(
        self, post: SocialPost, delivery: PlannedDelivery, done: dict[Network, PublishResult]
    ) -> PublishResult:
        publisher = self.publishers[delivery.network]

        if delivery.action is Action.RESUME:
            return await publisher.poll(delivery.result.remote_ref, delivery.media)

        upstream = done.get(publisher.depends_on) if publisher.depends_on else None
        return await publisher.publish(post, delivery.media, upstream)

    async def _plan_one(
        self,
        post: SocialPost,
        network: Network,
        previous: PublishResult | None,
        force: bool,
        resolve_media: bool,
    ) -> PlannedDelivery:
        body = post.body_for(network)
        publisher = self.publishers.get(network)

        if publisher is None:
            return PlannedDelivery(network, Action.BLOCKED, body, problem="sin credenciales configuradas")

        if previous and previous.status is PublishStatus.PUBLISHED and not force:
            return PlannedDelivery(network, Action.SKIP, body, result=previous, problem="ya publicado")

        media = post.pick_media(publisher.accepted_media)

        # Reanudar es la razón de ser del ledger: el archivo ya viajó y sólo falta saber
        # si el remoto terminó de procesarlo. Se pasa la media igualmente porque una
        # subida a YouTube interrumpida necesita mandar los bytes que faltan, y no se
        # resuelve su URL pública: eso ya se hizo en el intento anterior.
        if previous and previous.status is PublishStatus.PENDING and previous.remote_ref:
            return PlannedDelivery(network, Action.RESUME, body, media=media, result=previous)

        if problem := self._media_problem(publisher, media):
            return PlannedDelivery(network, Action.BLOCKED, body, media=media, problem=problem)

        if media and publisher.requires_public_url and resolve_media and not media.public_url:
            try:
                # Se cachea en el propio asset: varias redes comparten la misma variante y
                # subirla dos veces sería el desperdicio más caro del sistema.
                media.public_url = await self.media_host.public_url(media.path)
            except Exception as exc:  # noqa: BLE001 - el motivo llega al usuario tal cual
                return PlannedDelivery(network, Action.BLOCKED, body, media=media, problem=str(exc))

        return PlannedDelivery(network, Action.PUBLISH, body, media=media)

    @staticmethod
    def _media_problem(publisher: SocialPublisherPort, media: MediaAsset | None) -> str | None:
        if media is None:
            if publisher.requires_media:
                accepted = ", ".join(v.value for v in publisher.accepted_media)
                return f"necesita media y no hay ninguna variante de: {accepted}"
            return None

        limit = publisher.max_media_bytes
        if limit and media.size_bytes > limit:
            return (
                f"'{media.path.name}' pesa {media.size_bytes / 1024 / 1024:.1f} MB y el tope es "
                f"{limit / 1024 / 1024:.0f} MB"
            )
        return None
