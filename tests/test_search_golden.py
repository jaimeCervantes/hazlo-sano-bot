"""El bot recomienda lo mismo después de mover el catálogo a `posts`.

Golden capturado contra la tabla `products` ANTES de la migración (slice 3 de
docs/features/catalogo-unificado.md, repo comida-justa). Compara el *candidate pool*, que es
determinista: el ranking final aplica `RANDOM()` y compararlo sería una prueba intermitente.

Necesita la base compartida y las funciones de la migración 0024/0025 aplicadas; si no hay
DATABASE_URL o no está el golden, la prueba se salta en vez de fallar.
"""

import json
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

GOLDEN_PATH = Path(__file__).parent / "golden" / "search_golden.json"


def _database_url() -> str | None:
    """La URL vive en el .env del backend, no en el entorno del proceso de pytest."""
    try:
        from app.core.config import get_settings

        return get_settings().DATABASE_URL
    except Exception:
        return None

POOL_FROM_POSTS = text(
    """
    SELECT f.post_id AS id
    FROM search_posts_semantic(
        (SELECT embedding FROM post_translations WHERE post_id = :qid AND locale = 'es'),
        'es', 'es', :threshold, :pool_size
    ) f
    ORDER BY f.cosine_dist
    """
)

pytestmark = pytest.mark.skipif(
    not _database_url() or not GOLDEN_PATH.exists(),
    reason="needs the shared database and a captured golden",
)


@pytest.fixture
def golden() -> dict:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


async def test_candidate_pool_matches_the_pre_migration_golden(golden: dict) -> None:
    engine = create_async_engine(_database_url())

    try:
        async with engine.connect() as conn:
            for qid, expected_rows in golden["pools"].items():
                result = await conn.execute(
                    POOL_FROM_POSTS,
                    {
                        "qid": qid,
                        "threshold": golden["threshold"],
                        "pool_size": golden["pool_size"],
                    },
                )
                got = [row.id for row in result]
                expected = [row["id"] for row in expected_rows]

                assert got == expected, (
                    f"la consulta {qid} cambió de resultado\n"
                    f"  esperado: {expected}\n"
                    f"  obtenido: {got}"
                )
    finally:
        await engine.dispose()


async def test_a_publication_without_seller_can_still_be_recommended(golden: dict) -> None:
    """Lo que publica la gente desde el sitio no tiene vendedor todavía (llega en el slice 6).

    Con el INNER JOIN original quedaba fuera de toda recomendación, que es justo lo contrario de
    lo que persigue el catálogo unificado.
    """
    engine = create_async_engine(_database_url())

    try:
        async with engine.connect() as conn:
            definition = await conn.scalar(
                text(
                    "SELECT pg_get_functiondef(oid) FROM pg_proc "
                    "WHERE proname = 'search_posts_semantic'"
                )
            )

            assert definition is not None, "la función search_posts_semantic no está creada"
            assert "LEFT   JOIN sellers" in definition or "LEFT JOIN sellers" in definition
            assert "COALESCE(s.has_membership" in definition
    finally:
        await engine.dispose()
