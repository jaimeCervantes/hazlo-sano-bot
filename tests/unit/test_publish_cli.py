"""Tests del CLI de publicación: parseo de argumentos y salida en pantalla.

La salida importa porque es el único sitio donde el usuario se entera de qué pasó en
cada red, y sobre todo de qué hacer a continuación cuando algo quedó a medias.
"""

from pathlib import Path

import pytest

from app.domain.models.social_post import (
    MediaAsset,
    MediaVariant,
    Network,
    PublishResult,
    PublishStatus,
)
from app.use_cases.social import Action, PlannedDelivery, PublishReport
from scripts.publish import parse_args, parse_networks, print_plan, print_results


class StubPost:
    id = "2026-08-01-sueno"


def test_parse_networks_acepta_lista_separada_por_coma():
    assert parse_networks("instagram, telegram") == {Network.INSTAGRAM, Network.TELEGRAM}


def test_parse_networks_vacio_significa_todas():
    assert parse_networks(None) is None
    assert parse_networks("") is None


def test_parse_networks_rechaza_una_red_inventada():
    with pytest.raises(SystemExit):
        parse_networks("myspace")


def test_parse_args_por_defecto_publica_de_verdad():
    args = parse_args(["post.md"])
    assert args.archivo == Path("post.md")
    assert not args.dry_run and not args.retry and not args.force


def test_el_plan_muestra_el_motivo_de_cada_red_bloqueada(capsys, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x" * (3 * 1024 * 1024))

    report = PublishReport(
        post_id="2026-08-01-sueno",
        deliveries=[
            PlannedDelivery(
                Network.TELEGRAM,
                Action.PUBLISH,
                "copy",
                media=MediaAsset(variant=MediaVariant.VERTICAL, path=video),
            ),
            PlannedDelivery(
                Network.INSTAGRAM,
                Action.BLOCKED,
                "copy",
                problem="falta SOCIAL_MEDIA_PUBLIC_BASE_URL",
            ),
        ],
    )
    print_plan(StubPost(), report)
    out = capsys.readouterr().out

    assert "no se llamó a ninguna API" in out
    assert "3.0 MB" in out
    assert "falta SOCIAL_MEDIA_PUBLIC_BASE_URL" in out
    assert "1 red(es) bloqueada(s)" in out


def test_los_resultados_dicen_qué_hacer_con_lo_que_quedó_procesando(capsys):
    report = PublishReport(
        post_id="2026-08-01-sueno",
        deliveries=[
            PlannedDelivery(
                Network.FACEBOOK_PAGE,
                Action.PUBLISH,
                "copy",
                result=PublishResult(
                    network=Network.FACEBOOK_PAGE,
                    status=PublishStatus.PUBLISHED,
                    remote_url="https://www.facebook.com/1_2",
                ),
            ),
            PlannedDelivery(
                Network.INSTAGRAM,
                Action.PUBLISH,
                "copy",
                result=PublishResult(network=Network.INSTAGRAM, status=PublishStatus.PENDING, remote_ref="container-1"),
            ),
        ],
    )
    print_results(StubPost(), report)
    out = capsys.readouterr().out

    assert "https://www.facebook.com/1_2" in out
    assert "instagram sigue(n) procesando" in out
    assert "reanuda sin volver a subir" in out


def test_un_fallo_se_marca_y_explica_el_reintento(capsys):
    report = PublishReport(
        post_id="2026-08-01-sueno",
        deliveries=[
            PlannedDelivery(
                Network.THREADS,
                Action.PUBLISH,
                "copy",
                result=PublishResult(network=Network.THREADS, status=PublishStatus.FAILED, error="token vencido"),
            )
        ],
    )
    print_results(StubPost(), report)
    out = capsys.readouterr().out

    assert "✗" in out and "token vencido" in out
    assert "lo que ya salió no se republica" in out


def test_el_muro_personal_no_se_reporta_como_publicado(capsys):
    """Depende de un click humano y desde el CLI no hay forma de saber si se confirmó."""
    report = PublishReport(
        post_id="2026-08-01-sueno",
        deliveries=[
            PlannedDelivery(
                Network.FACEBOOK_PERSONAL,
                Action.PUBLISH,
                "copy",
                result=PublishResult(network=Network.FACEBOOK_PERSONAL, status=PublishStatus.MANUAL_CONFIRMATION),
            )
        ],
    )
    print_results(StubPost(), report)
    out = capsys.readouterr().out

    assert "falta 1 click" in out
    assert "→" in out
    assert "✓" not in out, "el marcador de publicado no debe aparecer sin confirmación humana"
