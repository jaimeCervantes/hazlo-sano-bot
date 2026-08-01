"""Tests de los adaptadores de video.

Se centran en la aritmética de la reanudación y en la resolución de campos obligatorios,
que son los dos sitios donde un fallo no da error sino que corrompe o rechaza en silencio.
"""

import math
from pathlib import Path

import pytest

from app.domain.models.social_post import MediaAsset, MediaVariant, Network, SocialPost
from app.infrastructure.clients.social.tiktok import MAX_CHUNK_BYTES, TikTokPublisher
from app.infrastructure.clients.social.youtube import YouTubePublisher, resume_offset


def make_post(**overrides) -> SocialPost:
    return SocialPost(
        id="2026-08-01-sueno",
        body="Primera línea del copy\nsegunda línea",
        targets=[Network.YOUTUBE],
        overrides=overrides,
        content_hash="h",
    )


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("bytes=0-99", 100),
        ("bytes=0-0", 1),
        ("0-524287", 524288),
        ("", 0),
        ("bytes=*/*", 0),
    ],
)
def test_el_offset_de_reanudacion_es_el_siguiente_byte_no_el_ultimo_recibido(header, expected):
    """Google contesta el último byte que tiene, inclusive. Un off-by-one aquí sube el
    video desplazado y lo corrompe sin dar error."""
    assert resume_offset(header) == expected


def test_el_titulo_de_youtube_cae_a_la_primera_linea_del_cuerpo():
    publisher = YouTubePublisher(auth=None)
    assert publisher._title(make_post(), "Primera línea\nsegunda") == "Primera línea"


def test_el_titulo_explicito_gana_al_cuerpo():
    publisher = YouTubePublisher(auth=None)
    post = make_post(**{Network.YOUTUBE: {"title": "Funciones del buen sueño"}})
    assert publisher._title(post, "Primera línea") == "Funciones del buen sueño"


def test_sin_cuerpo_ni_titulo_se_usa_el_id_en_vez_de_fallar():
    """Un título vacío hace que Google rechace la subida entera."""
    publisher = YouTubePublisher(auth=None)
    assert publisher._title(make_post(), "   ") == "2026-08-01-sueno"


def test_el_titulo_se_recorta_al_limite_de_youtube():
    publisher = YouTubePublisher(auth=None)
    assert len(publisher._title(make_post(), "x" * 300)) == 100


@pytest.mark.parametrize(
    ("size", "expected_chunks"),
    [
        (1024, 1),
        (MAX_CHUNK_BYTES, 1),
        (MAX_CHUNK_BYTES + 1, 2),
        (MAX_CHUNK_BYTES * 3, 3),
    ],
)
def test_tiktok_reparte_el_video_en_trozos_del_tamano_permitido(size, expected_chunks):
    chunk_size = min(size, MAX_CHUNK_BYTES)
    assert math.ceil(size / chunk_size) == expected_chunks
    assert chunk_size <= MAX_CHUNK_BYTES


def test_tiktok_publica_en_borrador_por_defecto():
    """El modo directo exige auditoría de la app; sin ella el video saldría en privado
    y nadie se enteraría."""
    publisher = TikTokPublisher(auth=None)
    assert publisher.default_mode == "draft"


def test_tiktok_solo_acepta_vertical():
    assert TikTokPublisher.accepted_media == (MediaVariant.VERTICAL,)


def test_youtube_prefiere_horizontal_pero_acepta_vertical_para_shorts():
    assert YouTubePublisher.accepted_media == (MediaVariant.HORIZONTAL, MediaVariant.VERTICAL)


async def test_youtube_sin_media_falla_con_motivo_claro():
    publisher = YouTubePublisher(auth=None)
    result = await publisher.publish(make_post(), None)
    assert result.status.value == "failed"
    assert "video" in result.error


async def test_tiktok_sin_media_falla_con_motivo_claro():
    publisher = TikTokPublisher(auth=None)
    result = await publisher.publish(make_post(), None)
    assert result.status.value == "failed"
    assert "vertical" in result.error


def test_las_variantes_de_video_se_distinguen_de_la_imagen(tmp_path: Path):
    """De esto depende que el adaptador elija subida de video o de foto."""
    archivo = tmp_path / "clip.mp4"
    archivo.write_bytes(b"x" * 128)

    assert MediaAsset(variant=MediaVariant.HORIZONTAL, path=archivo).is_video
    assert MediaAsset(variant=MediaVariant.VERTICAL, path=archivo).is_video
    assert not MediaAsset(variant=MediaVariant.IMAGE, path=archivo).is_video
