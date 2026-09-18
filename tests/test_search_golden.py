"""El bot sigue recomendando lo mismo para el catálogo heredado.

El golden nació en julio 2026 (slice 3 de docs/features/catalogo-unificado.md, repo comida-justa)
capturado contra la tabla `products`, ANTES de moverse a `posts`. Esa tabla ya no existe — se dio
de baja después de la migración —, así que desde 2026-09-17 el golden se recaptura directamente
desde `posts`/`post_translations` (ver `scripts/capture_search_golden.py`) y protege contra
regresiones *futuras* del ranking, no ya contra aquella migración puntual. Compara el *candidate
pool*, que es determinista: el ranking final aplica `RANDOM()` y compararlo sería una prueba
intermitente.

**Qué se afirma exactamente.** Desde el slice 4 el sitio indexa lo que publica la gente, así que
el pool crece con candidatos que en el golden no existían: exigir igualdad exacta convertiría la
feature entera en un fallo. Lo que no puede cambiar es el catálogo heredado — los 9 productos que
el bot ya recomendaba deben seguir apareciendo **todos y en el mismo orden** dentro de su propia
consulta. Por eso la comparación filtra el pool de cada consulta contra los ids de ESA misma
consulta en el golden (no contra la unión de las 9): protege contra la regresión real (que mover
el catálogo altere el ranking) sin fallar cuando un producto vecino, trackeado por otra consulta,
aparece legítimamente cerca también.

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
                        # El pool creció con lo publicado desde el sitio: se pide un tope más
                        # amplio para que los del golden no queden cortados por los nuevos.
                        "pool_size": golden["pool_size"] * 4,
                    },
                )
                got = [row.id for row in result]

                # El filtro es por consulta, no global: un id que el golden solo trackea para
                # OTRA consulta puede legítimamente aparecer cerca de esta también (catálogo
                # denso, productos parecidos). Filtrar con la unión de las 9 consultas metía ese
                # vecino ajeno en la comparación y la hacía fallar sin que el orden de lo propio
                # de esta consulta hubiera cambiado.
                expected_ids = {row["id"] for row in expected_rows}
                got_legacy = [post_id for post_id in got if post_id in expected_ids]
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
                text("SELECT pg_get_functiondef(oid) FROM pg_proc WHERE proname = 'search_posts_semantic'")
            )

            assert definition is not None, "la función search_posts_semantic no está creada"
            assert "LEFT   JOIN sellers" in definition or "LEFT JOIN sellers" in definition
            assert "COALESCE(s.has_membership" in definition
    finally:
        await engine.dispose()
