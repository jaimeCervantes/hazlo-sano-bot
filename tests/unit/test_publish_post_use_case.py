"""Tests del fan-out de publicación.

Lo que se protege aquí, en orden de importancia:

1. Un fallo en una red no arrastra a las demás.
2. Reanudar no vuelve a subir el archivo.
3. Volver a ejecutar el mismo post no republica.
"""

from pathlib import Path

import pytest

from app.domain.models.social_post import (
    MediaAsset,
    MediaVariant,
    Network,
    PublishResult,
    PublishStatus,
    SocialPost,
)
from app.domain.ports.social import MediaHostPort, SocialPublisherPort
from app.use_cases.social import Action, PublishPostUseCase
from tests.mocks import InMemorySocialPostRepository


class FakePublisher(SocialPublisherPort):
    def __init__(
        self,
        network: Network,
        *,
        accepted_media: tuple[MediaVariant, ...] = (),
        requires_public_url: bool = False,
        requires_media: bool = False,
        max_media_bytes: int | None = None,
        depends_on: Network | None = None,
        outcome: PublishResult | Exception | None = None,
        poll_outcome: PublishResult | None = None,
    ):
        self.network = network
        self.accepted_media = accepted_media
        self.requires_public_url = requires_public_url
        self.requires_media = requires_media
        self.max_media_bytes = max_media_bytes
        self.depends_on = depends_on
        self._outcome = outcome
        self._poll_outcome = poll_outcome
        self.publish_calls: list[tuple[MediaAsset | None, PublishResult | None]] = []
        self.poll_calls: list[tuple[str, MediaAsset | None]] = []

    async def publish(self, post, media, upstream=None):
        self.publish_calls.append((media, upstream))
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome or PublishResult(
            network=self.network, status=PublishStatus.PUBLISHED, remote_ref=f"{self.network.value}-1"
        )

    async def poll(self, remote_ref, media=None):
        self.poll_calls.append((remote_ref, media))
        return self._poll_outcome or PublishResult(network=self.network, status=PublishStatus.PUBLISHED)


class CountingMediaHost(MediaHostPort):
    def __init__(self, base: str = "https://cdn.test"):
        self.base = base
        self.calls: list[Path] = []

    async def public_url(self, path: Path) -> str:
        self.calls.append(path)
        return f"{self.base}/{path.name}"


@pytest.fixture
def image(tmp_path: Path) -> MediaAsset:
    path = tmp_path / "sueno.jpg"
    path.write_bytes(b"x" * 2048)
    return MediaAsset(variant=MediaVariant.IMAGE, path=path)


def make_post(targets: list[Network], media: MediaAsset | None = None, **kwargs) -> SocialPost:
    return SocialPost(
        id="2026-08-01-sueno",
        body="copy por defecto",
        targets=targets,
        media={media.variant: media} if media else {},
        content_hash="hash-1",
        **kwargs,
    )


def build(publishers: list[FakePublisher], repo=None, host=None):
    repo = repo or InMemorySocialPostRepository()
    host = host or CountingMediaHost()
    use_case = PublishPostUseCase({p.network: p for p in publishers}, repo, host)
    return use_case, repo, host


async def test_una_red_que_falla_no_arrastra_a_las_demas(image):
    ok = FakePublisher(Network.TELEGRAM, accepted_media=(MediaVariant.IMAGE,))
    ko = FakePublisher(
        Network.INSTAGRAM,
        accepted_media=(MediaVariant.IMAGE,),
        requires_public_url=True,
        outcome=PublishResult(network=Network.INSTAGRAM, status=PublishStatus.FAILED, error="token vencido"),
    )
    use_case, repo, _ = build([ok, ko])

    report = await use_case.execute(make_post([Network.TELEGRAM, Network.INSTAGRAM], image))

    assert not report.ok
    assert [d.network for d in report.failed] == [Network.INSTAGRAM]
    assert report.failed[0].result.error == "token vencido"

    stored = await repo.get_deliveries("2026-08-01-sueno")
    assert stored[Network.TELEGRAM].status is PublishStatus.PUBLISHED
    assert stored[Network.INSTAGRAM].status is PublishStatus.FAILED


async def test_un_adaptador_que_revienta_se_degrada_a_fallo(image):
    """Una excepción es un bug nuestro, pero tampoco puede tumbar al resto."""
    ok = FakePublisher(Network.TELEGRAM, accepted_media=(MediaVariant.IMAGE,))
    boom = FakePublisher(Network.THREADS, accepted_media=(MediaVariant.IMAGE,), outcome=RuntimeError("kaboom"))
    use_case, repo, _ = build([ok, boom])

    await use_case.execute(make_post([Network.TELEGRAM, Network.THREADS], image))

    stored = await repo.get_deliveries("2026-08-01-sueno")
    assert stored[Network.TELEGRAM].status is PublishStatus.PUBLISHED
    assert stored[Network.THREADS].status is PublishStatus.FAILED
    assert "kaboom" in stored[Network.THREADS].error


async def test_reanudar_consulta_el_contenedor_y_no_vuelve_a_subir(image):
    """El caso que justifica el ledger entero: el archivo ya viajó."""
    repo = InMemorySocialPostRepository()
    await repo.record_delivery(
        "2026-08-01-sueno",
        PublishResult(network=Network.INSTAGRAM, status=PublishStatus.PENDING, remote_ref="container-99"),
    )

    ig = FakePublisher(Network.INSTAGRAM, accepted_media=(MediaVariant.IMAGE,), requires_public_url=True)
    use_case, repo, host = build([ig], repo=repo)

    report = await use_case.execute(make_post([Network.INSTAGRAM], image))

    ref, media = ig.poll_calls[0]
    assert ref == "container-99"
    assert media is image, "YouTube necesita el archivo para mandar los bytes que falten"
    assert ig.publish_calls == [], "reanudar no debe volver a subir el archivo"
    assert host.calls == [], "reanudar no debe volver a resolver la URL pública"
    assert report.deliveries[0].action is Action.RESUME
    assert report.ok


async def test_reejecutar_no_republica_salvo_force(image):
    tg = FakePublisher(Network.TELEGRAM, accepted_media=(MediaVariant.IMAGE,))
    use_case, repo, _ = build([tg])
    post = make_post([Network.TELEGRAM], image)

    await use_case.execute(post)
    assert len(tg.publish_calls) == 1

    second = await use_case.execute(post)
    assert len(tg.publish_calls) == 1, "ya estaba publicado"
    assert second.deliveries[0].action is Action.SKIP

    await use_case.execute(post, force=True)
    assert len(tg.publish_calls) == 2, "--force sí debe republicar"


async def test_la_url_publica_se_resuelve_una_sola_vez_para_todas_las_redes(image):
    """Subir el mismo archivo dos veces sería el desperdicio más caro del sistema."""
    ig = FakePublisher(Network.INSTAGRAM, accepted_media=(MediaVariant.IMAGE,), requires_public_url=True)
    th = FakePublisher(Network.THREADS, accepted_media=(MediaVariant.IMAGE,), requires_public_url=True)
    wa = FakePublisher(Network.WHATSAPP, accepted_media=(MediaVariant.IMAGE,), requires_public_url=True)
    use_case, _, host = build([ig, th, wa])

    await use_case.execute(make_post([Network.INSTAGRAM, Network.THREADS, Network.WHATSAPP], image))

    assert len(host.calls) == 1
    assert ig.publish_calls[0][0].public_url == "https://cdn.test/sueno.jpg"


async def test_el_muro_personal_recibe_la_url_de_la_pagina(image):
    page = FakePublisher(
        Network.FACEBOOK_PAGE,
        accepted_media=(MediaVariant.IMAGE,),
        outcome=PublishResult(
            network=Network.FACEBOOK_PAGE,
            status=PublishStatus.PUBLISHED,
            remote_ref="1_2",
            remote_url="https://www.facebook.com/1_2",
        ),
    )
    personal = FakePublisher(
        Network.FACEBOOK_PERSONAL,
        depends_on=Network.FACEBOOK_PAGE,
        outcome=PublishResult(network=Network.FACEBOOK_PERSONAL, status=PublishStatus.MANUAL_CONFIRMATION),
    )
    use_case, repo, _ = build([page, personal])

    await use_case.execute(make_post([Network.FACEBOOK_PERSONAL, Network.FACEBOOK_PAGE], image))

    _, upstream = personal.publish_calls[0]
    assert upstream is not None, "el muro personal debe correr después de la Página"
    assert upstream.remote_url == "https://www.facebook.com/1_2"

    stored = await repo.get_deliveries("2026-08-01-sueno")
    assert stored[Network.FACEBOOK_PERSONAL].status is PublishStatus.MANUAL_CONFIRMATION


async def test_media_que_excede_el_tope_se_bloquea_sin_llamar_a_la_red(tmp_path):
    big = tmp_path / "video.mp4"
    big.write_bytes(b"x" * (60 * 1024 * 1024))
    asset = MediaAsset(variant=MediaVariant.VERTICAL, path=big)

    tg = FakePublisher(Network.TELEGRAM, accepted_media=(MediaVariant.VERTICAL,), max_media_bytes=50 * 1024 * 1024)
    use_case, repo, _ = build([tg])

    report = await use_case.execute(make_post([Network.TELEGRAM], asset))

    assert tg.publish_calls == [], "no se sube un archivo que ya se sabe que rebota"
    assert report.blocked[0].problem is not None
    assert "60.0 MB" in report.blocked[0].problem and "50 MB" in report.blocked[0].problem
    stored = await repo.get_deliveries("2026-08-01-sueno")
    assert stored[Network.TELEGRAM].status is PublishStatus.FAILED


async def test_red_que_exige_media_sin_variante_disponible_se_bloquea(image):
    ig = FakePublisher(Network.INSTAGRAM, accepted_media=(MediaVariant.VERTICAL,), requires_media=True)
    use_case, _, _ = build([ig])

    report = await use_case.execute(make_post([Network.INSTAGRAM], image))  # sólo hay IMAGE, pide VERTICAL

    assert ig.publish_calls == []
    assert "vertical" in report.blocked[0].problem


async def test_el_dry_run_no_publica_ni_escribe(image):
    tg = FakePublisher(Network.TELEGRAM, accepted_media=(MediaVariant.IMAGE,))
    use_case, repo, _ = build([tg])

    report = await use_case.plan(make_post([Network.TELEGRAM], image))

    assert report.deliveries[0].action is Action.PUBLISH
    assert tg.publish_calls == []
    assert repo.posts == {} and repo.deliveries == {}


async def test_cada_red_recibe_su_propio_copy(image):
    tg = FakePublisher(Network.TELEGRAM, accepted_media=(MediaVariant.IMAGE,))
    ig = FakePublisher(Network.INSTAGRAM, accepted_media=(MediaVariant.IMAGE,), requires_public_url=True)
    use_case, _, _ = build([tg, ig])

    post = make_post(
        [Network.TELEGRAM, Network.INSTAGRAM],
        image,
        overrides={Network.INSTAGRAM: {"body": "con #hashtags"}},
    )
    report = await use_case.plan(post)

    bodies = {d.network: d.body for d in report.deliveries}
    assert bodies[Network.INSTAGRAM] == "con #hashtags"
    assert bodies[Network.TELEGRAM] == "copy por defecto"


async def test_only_limita_las_redes_ejecutadas(image):
    tg = FakePublisher(Network.TELEGRAM, accepted_media=(MediaVariant.IMAGE,))
    ig = FakePublisher(Network.INSTAGRAM, accepted_media=(MediaVariant.IMAGE,), requires_public_url=True)
    use_case, _, _ = build([tg, ig])

    report = await use_case.execute(make_post([Network.TELEGRAM, Network.INSTAGRAM], image), only={Network.TELEGRAM})

    assert len(report.deliveries) == 1
    assert ig.publish_calls == []
