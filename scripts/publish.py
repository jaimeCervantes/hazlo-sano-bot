"""Publica un contenido en todas las redes con un solo comando.

    uv run python -m scripts.publish ./posts/2026-08-01-sueno.md --dry-run
    uv run python -m scripts.publish ./posts/2026-08-01-sueno.md
    uv run python -m scripts.publish ./posts/2026-08-01-sueno.md --only instagram,telegram
    uv run python -m scripts.publish ./posts/2026-08-01-sueno.md --retry
    uv run python -m scripts.publish ./posts/2026-08-01-sueno.md --status

Ejecuta `--dry-run` la primera vez con cada red: valida credenciales, media y tamaños
sin llamar a ninguna API.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from app.core.config import get_settings
from app.domain.models.social_post import Network, PublishStatus, SocialPost
from app.infrastructure.clients.social.factory import build_publishers
from app.infrastructure.clients.social.media_host import StaticBaseUrlMediaHost
from app.infrastructure.content import PostFileError, parse_post_file
from app.infrastructure.database import AsyncSessionLocal
from app.infrastructure.db.repositories.social_post import PostgresSocialPostRepository
from app.use_cases.social import Action, PlannedDelivery, PublishPostUseCase, PublishReport

STATUS_LABEL = {
    PublishStatus.PUBLISHED: "ok",
    PublishStatus.FAILED: "falló",
    PublishStatus.PENDING: "procesando",
    PublishStatus.MANUAL_CONFIRMATION: "falta 1 click",
    PublishStatus.SKIPPED: "omitida",
}

ACTION_LABEL = {
    Action.PUBLISH: "publicar",
    Action.RESUME: "reanudar",
    Action.SKIP: "omitir",
    Action.BLOCKED: "bloqueada",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="publish",
        description="Publica un contenido en varias redes a la vez.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("archivo", type=Path, help="archivo markdown con frontmatter")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="muestra qué se enviaría a cada red sin llamar a ninguna API",
    )
    parser.add_argument(
        "--only",
        metavar="REDES",
        help=f"limita a estas redes, separadas por coma ({', '.join(n.value for n in Network)})",
    )
    parser.add_argument(
        "--retry",
        action="store_true",
        help="reanuda las que quedaron procesando y reintenta las que fallaron",
    )
    parser.add_argument("--force", action="store_true", help="republica incluso lo que ya salió")
    parser.add_argument("--status", action="store_true", help="sólo muestra el estado registrado")
    return parser.parse_args(argv)


def parse_networks(raw: str | None) -> set[Network] | None:
    if not raw:
        return None
    try:
        return {Network(name.strip()) for name in raw.split(",") if name.strip()}
    except ValueError as exc:
        raise SystemExit(f"red desconocida en --only: {exc}") from exc


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()

    try:
        post = parse_post_file(args.archivo)
    except (PostFileError, OSError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 2

    # El navegador sólo se abre cuando se va a publicar de verdad.
    publishers = build_publishers(settings, open_browser=not (args.dry_run or args.status))
    media_host = StaticBaseUrlMediaHost(settings.SOCIAL_MEDIA_PUBLIC_BASE_URL)

    async with AsyncSessionLocal() as session:
        use_case = PublishPostUseCase(publishers, PostgresSocialPostRepository(session), media_host)
        only = parse_networks(args.only)

        if args.status:
            return await show_status(use_case, post)

        if args.dry_run:
            report = await use_case.plan(post, only=only, force=args.force)
            print_plan(post, report)
            return 0 if not report.blocked else 1

        report = await use_case.execute(post, only=only, force=args.force or False)
        print_results(post, report)
        return 0 if report.ok else 1


async def show_status(use_case: PublishPostUseCase, post: SocialPost) -> int:
    report = await use_case.plan(post, resolve_media=False)
    print(f"\n  {post.id}\n")
    for delivery in report.deliveries:
        state = STATUS_LABEL.get(delivery.result.status, "sin publicar") if delivery.result else "sin publicar"
        detail = (delivery.result.remote_url or delivery.result.error or "") if delivery.result else ""
        print(f"  {delivery.network.value:<20} {state:<16} {detail}")
    print()
    return 0


def print_plan(post: SocialPost, report: PublishReport) -> None:
    print(f"\n  {post.id}  ·  simulación, no se llamó a ninguna API\n")
    for delivery in report.deliveries:
        print(f"  {delivery.network.value:<20} {ACTION_LABEL[delivery.action]:<12} {_describe(delivery)}")

    if report.blocked:
        print(f"\n  {len(report.blocked)} red(es) bloqueada(s): corrígelas antes de publicar.")
    print()


def print_results(post: SocialPost, report: PublishReport) -> None:
    print(f"\n  {post.id}\n")
    for delivery in report.deliveries:
        if delivery.action is Action.BLOCKED:
            print(f"  ✗ {delivery.network.value:<20} {'bloqueada':<16} {delivery.problem}")
            continue

        result = delivery.result
        if result is None:
            continue

        mark = {
            PublishStatus.PUBLISHED: "✓",
            PublishStatus.FAILED: "✗",
            PublishStatus.PENDING: "…",
            PublishStatus.MANUAL_CONFIRMATION: "→",
            PublishStatus.SKIPPED: "·",
        }.get(result.status, " ")
        detail = result.remote_url or result.error or ""
        print(f"  {mark} {delivery.network.value:<20} {STATUS_LABEL[result.status]:<16} {detail}")

    if report.pending:
        redes = ", ".join(d.network.value for d in report.pending)
        print(f"\n  {redes} sigue(n) procesando. Ejecuta --retry en un rato: reanuda sin volver a subir.")
    if report.failed or report.blocked:
        print("\n  --retry reintenta sólo lo que falló; lo que ya salió no se republica.")
    print()


def _describe(delivery: PlannedDelivery) -> str:
    if delivery.problem:
        return delivery.problem
    if delivery.media is None:
        return "sólo texto"

    size_mb = delivery.media.size_bytes / 1024 / 1024
    target = delivery.media.public_url or delivery.media.path.name
    return f"{delivery.media.variant.value} · {size_mb:.1f} MB · {target}"


def main() -> int:
    args = parse_args()
    if args.retry:
        # Reintentar es re-ejecutar: lo publicado se omite por el ledger y lo que quedó a
        # medias se reanuda desde su contenedor.
        args.force = False
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
