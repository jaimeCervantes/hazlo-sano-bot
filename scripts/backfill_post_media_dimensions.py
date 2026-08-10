"""Rellena `post_media.width` y `post_media.height` de lo que ya estaba publicado.

Slice 1 de `docs/features/dimensiones-de-media.md` (repo comida-justa). La migración
`0030` añade las dos columnas nulables; esto las llena para las filas existentes.

Va aparte de la migración a propósito: descarga un archivo por fila, y una migración no
debe depender de que quince descargas por la red salgan bien.

**Solo imágenes.** Medir un vídeo pediría `ffprobe`; los 8 vídeos se quedan en `NULL` y la
web los sigue pintando a 16:9, que es lo que hacía ya.

**Se leen los primeros bytes, no la imagen entera.** Ancho y alto viven en la cabecera de
PNG, JPEG, GIF y WebP, así que no hace falta ninguna dependencia nueva ni decodificar nada.

Es aditivo y reversible: hoy las columnas son `NULL` y se vuelve atrás con

    UPDATE post_media SET width = NULL, height = NULL;

Uso:
    uv run python scripts/backfill_post_media_dimensions.py --dry-run
    uv run python scripts/backfill_post_media_dimensions.py
"""

import argparse
import asyncio
import struct
import sys
import urllib.request
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.infrastructure.database import engine  # noqa: E402

# Con la cabecera sobra para los cuatro formatos; se pide de más por si un JPEG mete
# miniaturas EXIF voluminosas antes del marcador SOF.
_HEADER_BYTES = 256 * 1024

_SELECT_IMAGES = text(
    """
    SELECT id::text AS id, url
    FROM post_media
    WHERE type = 'image' AND (width IS NULL OR height IS NULL)
    ORDER BY id
    """
)

_UPDATE_ONE = text("UPDATE post_media SET width = :width, height = :height WHERE id = CAST(:id AS uuid)")


def _size_from_png(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def _size_from_gif(data: bytes) -> tuple[int, int] | None:
    if len(data) < 10 or data[:3] != b"GIF":
        return None
    width, height = struct.unpack("<HH", data[6:10])
    return width, height


def _size_from_webp(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None

    chunk = data[12:16]
    if chunk == b"VP8X":
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return width, height
    if chunk == b"VP8 ":
        width = struct.unpack("<H", data[26:28])[0] & 0x3FFF
        height = struct.unpack("<H", data[28:30])[0] & 0x3FFF
        return width, height
    if chunk == b"VP8L":
        bits = struct.unpack("<I", data[21:25])[0]
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def _size_from_jpeg(data: bytes) -> tuple[int, int] | None:
    """Recorre los marcadores hasta el SOF, que es el único que trae las medidas."""
    if len(data) < 4 or data[0] != 0xFF or data[1] != 0xD8:
        return None

    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            i += 1
            continue

        marker = data[i + 1]
        # SOF0..SOF15 menos DHT (c4), JPG (c8) y DAC (cc), que no describen la trama.
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            return width, height

        i += 2 + struct.unpack(">H", data[i + 2 : i + 4])[0]
    return None


def read_dimensions(data: bytes) -> tuple[int, int] | None:
    """Ancho y alto, o `None` si el formato no se reconoce."""
    for reader in (_size_from_png, _size_from_gif, _size_from_webp, _size_from_jpeg):
        size = reader(data)
        if size and size[0] > 0 and size[1] > 0:
            return size
    return None


def fetch_header(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hazlo-sano-backfill"})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        return response.read(_HEADER_BYTES)


async def main(dry_run: bool) -> int:
    async with engine.begin() as conn:
        rows = (await conn.execute(_SELECT_IMAGES)).mappings().all()

    print(f"{len(rows)} imágenes sin medir\n")

    measured: list[dict[str, object]] = []
    for row in rows:
        try:
            size = read_dimensions(fetch_header(row["url"]))
        except Exception as error:  # noqa: BLE001 - una URL caída no debe abortar el resto
            print(f"  ERROR  {error}  {row['url'][:70]}")
            continue

        if size is None:
            print(f"  ?????  formato no reconocido  {row['url'][:70]}")
            continue

        width, height = size
        shape = "vertical" if height > width else "apaisada" if width > height else "cuadrada"
        print(f"  {width:>5}x{height:<5}  {shape}")
        measured.append({"id": row["id"], "width": width, "height": height})

    print(f"\nmedidas: {len(measured)}/{len(rows)}")

    if dry_run:
        print("--dry-run: no se escribe nada")
        return 0

    if measured:
        async with engine.begin() as conn:
            for item in measured:
                await conn.execute(_UPDATE_ONE, item)

    print(f"escritas: {len(measured)}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="mide y no escribe")
    args = parser.parse_args()

    raise SystemExit(asyncio.run(main(args.dry_run)))
