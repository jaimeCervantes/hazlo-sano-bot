"""Lee el archivo de contenido y lo convierte en un `SocialPost`.

Un archivo por publicación: markdown con frontmatter YAML. El cuerpo es el copy por
defecto y cada red puede traer el suyo, porque una sola cadena para todas se nota —
Instagram quiere hashtags, WhatsApp otro tono, YouTube título y descripción separados.

    ---
    id: 2026-08-01-sueno-profundo
    media:
      vertical: ./media/sueno-9x16.mp4
      image: ./media/sueno.jpg
    targets: [instagram, telegram, youtube]
    overrides:
      instagram:
        body: |
          Texto para IG
          #sueño #descanso
      youtube:
        title: Funciones del buen sueño
    ---
    Copy por defecto para el resto de redes.
"""

import hashlib
from pathlib import Path
from typing import Any

import yaml

from app.domain.models.social_post import MediaAsset, MediaVariant, Network, SocialPost

FRONTMATTER_DELIMITER = "---"


class PostFileError(ValueError):
    """El archivo no describe una publicación válida.

    Se prefiere fallar aquí y con el motivo exacto: un error de dedo en `targets` que
    llegue hasta el adaptador se manifiesta como un fallo de red, que es mucho más caro
    de diagnosticar que un mensaje al parsear.
    """


def parse_post_file(path: Path) -> SocialPost:
    raw = path.read_text(encoding="utf-8")
    front_matter, body = _split_front_matter(raw, path)

    post_id = front_matter.get("id")
    if not post_id:
        raise PostFileError(f"{path}: falta `id`, que es la clave de idempotencia en el ledger")

    return SocialPost(
        id=str(post_id),
        body=body.strip(),
        targets=_parse_targets(front_matter.get("targets"), path),
        # Las rutas se resuelven contra la carpeta del archivo, no contra el directorio
        # de trabajo: así el post se puede publicar desde cualquier sitio.
        media=_parse_media(front_matter.get("media"), path.parent, path),
        overrides=_parse_overrides(front_matter.get("overrides"), path),
        content_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
    )


def _split_front_matter(raw: str, path: Path) -> tuple[dict[str, Any], str]:
    lines = raw.splitlines()
    if not lines or lines[0].strip() != FRONTMATTER_DELIMITER:
        raise PostFileError(f"{path}: el archivo debe empezar con una línea `---` de frontmatter")

    try:
        closing = next(i for i, line in enumerate(lines[1:], start=1) if line.strip() == FRONTMATTER_DELIMITER)
    except StopIteration:
        raise PostFileError(f"{path}: el frontmatter no se cierra con `---`") from None

    try:
        front_matter = yaml.safe_load("\n".join(lines[1:closing])) or {}
    except yaml.YAMLError as exc:
        raise PostFileError(f"{path}: el frontmatter no es YAML válido: {exc}") from exc

    if not isinstance(front_matter, dict):
        raise PostFileError(f"{path}: el frontmatter debe ser un mapa de claves, no {type(front_matter).__name__}")

    return front_matter, "\n".join(lines[closing + 1 :])


def _parse_targets(raw: Any, path: Path) -> list[Network]:
    if not raw:
        raise PostFileError(f"{path}: falta `targets`; sin redes destino no hay nada que publicar")
    if not isinstance(raw, list):
        raise PostFileError(f"{path}: `targets` debe ser una lista")

    targets = [Network(_valid_network(name, path, field="targets")) for name in raw]

    duplicates = {t for t in targets if targets.count(t) > 1}
    if duplicates:
        raise PostFileError(f"{path}: redes repetidas en `targets`: {', '.join(sorted(duplicates))}")
    return targets


def _parse_media(raw: Any, base_dir: Path, path: Path) -> dict[MediaVariant, MediaAsset]:
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise PostFileError(f"{path}: `media` debe ser un mapa de variante a ruta")

    media: dict[MediaVariant, MediaAsset] = {}
    for variant_name, rel_path in raw.items():
        try:
            variant = MediaVariant(variant_name)
        except ValueError:
            valid = ", ".join(v.value for v in MediaVariant)
            raise PostFileError(f"{path}: variante de media desconocida '{variant_name}'. Válidas: {valid}") from None

        asset_path = (base_dir / str(rel_path)).resolve()
        if not asset_path.is_file():
            raise PostFileError(f"{path}: el archivo de media '{rel_path}' no existe (buscado en {asset_path})")
        media[variant] = MediaAsset(variant=variant, path=asset_path)

    return media


def _parse_overrides(raw: Any, path: Path) -> dict[Network, dict[str, Any]]:
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise PostFileError(f"{path}: `overrides` debe ser un mapa de red a ajustes")

    overrides: dict[Network, dict[str, Any]] = {}
    for network_name, options in raw.items():
        network = Network(_valid_network(network_name, path, field="overrides"))
        if not isinstance(options, dict):
            raise PostFileError(f"{path}: los overrides de '{network_name}' deben ser un mapa de ajustes")
        overrides[network] = options

    return overrides


def _valid_network(name: Any, path: Path, field: str) -> str:
    try:
        return Network(name).value
    except ValueError:
        valid = ", ".join(n.value for n in Network)
        raise PostFileError(f"{path}: red desconocida '{name}' en `{field}`. Válidas: {valid}") from None
