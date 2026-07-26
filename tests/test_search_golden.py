"""El bot recomienda lo mismo después de mover el catálogo a `posts`.

Golden capturado contra la tabla `products` ANTES de la migración (slice 3 de
docs/features/catalogo-unificado.md, repo comida-justa). Compara el *candidate pool*, que es
determinista: el ranking final aplica `RANDOM()` y compararlo sería una prueba intermitente.

**Qué se afirma exactamente.** Desde el slice 4 el sitio indexa lo que publica la gente, así que
el pool crece con candidatos que en el golden no existían: exigir igualdad exacta convertiría la
feature entera en un fallo. Lo que no puede cambiar es el catálogo heredado — los 9 productos que
el bot ya recomendaba deben seguir apareciendo **todos y en el mismo orden**. Por eso la
comparación se hace sobre el pool filtrado a los ids del golden: protege contra la regresión real
(que mover el catálogo altere el ranking) sin prohibir lo que la feature persigue.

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
    legacy_ids = {row["id"] for rows in golden["pools"].values() for row in rows}

    try:
        async with engine.connect() as conn:
            for qid, expected_rows in golden["pools"].items():
                result = await conn.execute(
                    POOL_FROM_POSTS,
                    {
                        "qid": qid,
                        "threshold": golden["threshold"],
                        # El pool creció con lo publicado desde el sitio: se pide un tope más
                        # amplio para que los del golden no queden cortados por los nuevos.
                        "pool_size": golden["pool_size"] * 4,
                    },
                )
                got = [row.id for row in result]
                got_legacy = [post_id for post_id in got if post_id in legacy_ids]
                expected = [row["id"] for row in expected_rows]

                assert got_legacy == expected, (
                    f"la consulta {qid} cambió el orden del catálogo heredado\n"
                    f"  esperado: {expected}\n"
                    f"  obtenido: {got_legacy}\n"
                    f"  pool completo: {got}"
                )
    finally:
        await engine.dispose()


async def test_publications_from_the_website_now_compete_in_the_pool(golden: dict) -> None:
    """El cierre del criterio 2 del slice 3: sin embedding eran invisibles para el bot.

    Complementa al golden — aquel prohíbe que el catálogo heredado cambie, este exige que lo
    publicado en el sitio efectivamente entre a competir. Sin esta prueba, borrar los embeddings
    nuevos dejaría el golden en verde.
    """
    engine = create_async_engine(_database_url())
    legacy_ids = {row["id"] for rows in golden["pools"].values() for row in rows}
    any_qid = next(iter(golden["pools"]))

    try:
        async with engine.connect() as conn:
            pending = await conn.scalar(
                text(
                    "SELECT COUNT(*) FROM post_translations t "
                    "JOIN posts p ON p.id = t.post_id "
                    "WHERE p.kind = 'producto' AND t.embedding IS NULL"
                )
            )
            assert pending == 0, f"{pending} productos siguen sin indexar"

            result = await conn.execute(
                POOL_FROM_POSTS,
                {"qid": any_qid, "threshold": None, "pool_size": 50},
            )
            got = [row.id for row in result]

            assert [post_id for post_id in got if post_id not in legacy_ids], (
                "ninguna publicación hecha desde el sitio entró al pool"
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
