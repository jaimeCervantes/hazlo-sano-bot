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
el bot ya recomendaba deben seguir donde estaban.

**Se compara la distancia, no el puesto (2026-09-16).** Antes se comparaba el ORDEN de esos 9
dentro de un pool truncado a 80 candidatos, y las dos cosas envejecieron mal contra una base viva:

- El catálogo pasó de aquellos 9 a 422 productos. Para «Suero natural» hay hoy 344 candidatos bajo
  el umbral y el número 80 está a 0.3006, así que cuatro heredados que están a 0.32 caían fuera del
  corte **con su distancia intacta hasta el último decimal**. Eso no es una regresión, es la
  feature funcionando, y por eso ya no se trunca.
- El orden entre dos productos separados por 0.000001 es ruido de desempate. La distancia no: mover
  una fila de `products` a `posts` no toca su vector, y dos vectores iguales dan el mismo número
  hasta el último bit. Igualar distancias conserva el orden y además dice **cuál** se movió y
  cuánto.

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
    SELECT f.post_id AS id, f.cosine_dist
    FROM search_posts_semantic(
        (SELECT embedding FROM post_translations WHERE post_id = :qid AND locale = 'es'),
        'es', 'es', :threshold, :pool_size
    ) f
    ORDER BY f.cosine_dist
    """
)

# Sin truncar, a propósito: el golden ya filtra por umbral, y lo que se compara es dónde está cada
# producto heredado, no si entra en un top-N que encoge cada vez que el sitio publica algo.
_UNTRUNCATED_POOL = 100_000

# Dos embeddings iguales dan exactamente la misma distancia. El margen es para el ruido del punto
# flotante, no para admitir cambios de contenido: con uno ancho, esta prueba dejaría pasar justo la
# regresión que existe para detectar.
_MAX_DISTANCE_DRIFT = 1e-6

# Productos cuyo embedding cambió DESPUÉS de capturar el golden. Se comprueba uno a uno: usados como
# consulta mueven TODAS las distancias, y como objetivo mueven solo su propia fila.
#
# No es una regresión de la migración: es contenido que se editó o se volvió a indexar en una base
# compartida que está viva, y el golden es de antes. Anotarlo aquí lo acepta una vez y deja el resto
# protegido al bit; la alternativa era un margen ancho que taparía cualquier deriva futura.
REINDEXED_SINCE_GOLDEN = {
    # 2026-09-16: 0.217033498 -> 0.222345466 visto desde «Agua de Avena con canela», y las nueve
    # distancias movidas cuando él mismo es la consulta.
    "6fc8a463-8a49-5004-bb98-6f60e46d01f2": "Electrolitos de frutos rojos",
}

pytestmark = pytest.mark.skipif(
    not _database_url() or not GOLDEN_PATH.exists(),
    reason="needs the shared database and a captured golden",
)


@pytest.fixture
def golden() -> dict:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


async def test_the_legacy_catalogue_keeps_its_pre_migration_distances(golden: dict) -> None:
    """Cada producto heredado sigue exactamente donde estaba, medido en distancia y no en puesto.

    Los heredados son las propias consultas del golden. Sus listas traen además productos del sitio desde que
    se recapturó el 2026-09-17; esos no se comparan, porque editarlos o retirarlos es el uso normal del catálogo.

    Si esta prueba se pone roja, el mensaje dice qué producto se movió y cuánto. Dos respuestas
    posibles: o alguien editó ese producto —y entonces va a `REINDEXED_SINCE_GOLDEN` con su fecha—,
    o la búsqueda cambió de verdad, que es la regresión que este golden existe para cazar.
    """
    engine = create_async_engine(_database_url())

    try:
        async with engine.connect() as conn:
            compared = 0

            for qid, expected_rows in golden["pools"].items():
                if qid in REINDEXED_SINCE_GOLDEN:
                    # El vector de la consulta ya no es el que se capturó, así que en esta consulta
                    # no hay una sola distancia comparable, no solo la del producto que cambió.
                    continue

                result = await conn.execute(
                    POOL_FROM_POSTS,
                    {"qid": qid, "threshold": golden["threshold"], "pool_size": _UNTRUNCATED_POOL},
                )
                now = {row.id: float(row.cosine_dist) for row in result}

                for expected in expected_rows:
                    post_id = expected["id"]
                    if post_id not in golden["pools"] or post_id in REINDEXED_SINCE_GOLDEN:
                        continue

                    assert post_id in now, (
                        f"la consulta {qid} ya no encuentra {post_id}, que el golden traía a "
                        f"distancia {expected['dist']:.9f}"
                    )
                    assert abs(now[post_id] - expected["dist"]) <= _MAX_DISTANCE_DRIFT, (
                        f"la consulta {qid} movió {post_id}: golden={expected['dist']:.9f} ahora={now[post_id]:.9f}"
                    )
                    compared += 1

            assert compared, "no quedó ninguna distancia por comparar: REINDEXED_SINCE_GOLDEN se comió el golden"
    finally:
        await engine.dispose()


async def test_publications_from_the_website_now_compete_in_the_pool(golden: dict) -> None:
    """El cierre del criterio 2 del slice 3: sin embedding eran invisibles para el bot.

    Complementa al golden — aquel prohíbe que el catálogo heredado se mueva, este exige que lo
    publicado en el sitio efectivamente entre a competir. Sin esta prueba, borrar los embeddings
    nuevos dejaría el golden en verde.

    Llevaba pegada una segunda afirmación —que no quedara ni un producto sin indexar— que la ponía
    roja por 179 traducciones **inglesas** que el bot no puede ver. Vive aparte desde 2026-09-16,
    en la prueba siguiente, para que un fallo de indexado no se confunda con este.
    """
    engine = create_async_engine(_database_url())
    legacy_ids = {row["id"] for rows in golden["pools"].values() for row in rows}
    any_qid = next(iter(golden["pools"]))

    try:
        async with engine.connect() as conn:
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


async def test_every_product_on_sale_is_indexed_in_spanish() -> None:
    """Todo lo que está a la venta tiene que poder salir recomendado.

    Se cuenta **solo `es`**, y no todas las locales como antes, porque es lo único que el bot puede
    llegar a ver: `search_posts_semantic` filtra `t.locale IN (p_locale, p_fallback_locale)` y tanto
    el bot como estas pruebas la llaman con `('es','es')`. Las traducciones inglesas sin embedding
    no son alcanzables por ninguna consulta suya.

    Nació marcada `xfail(strict=True)` por 2 productos '[PRUEBA]' de 2025 que seguían a la venta sin
    indexar — no había que indexarlos sino sacarlos del catálogo, porque indexarlos habría puesto un
    producto de prueba en la boca del bot ante una persona real. Ya no están, así que la prueba pasa
    y el marcador se retiró al hacer el merge (2026-09-18): desde aquí es una prueba normal, y
    volverse roja significa que hay catálogo a la venta que el bot no puede ver.
    """
    engine = create_async_engine(_database_url())

    try:
        async with engine.connect() as conn:
            pending = await conn.scalar(
                text(
                    "SELECT COUNT(*) FROM post_translations t "
                    "JOIN posts p ON p.id = t.post_id "
                    "WHERE p.kind = 'producto' AND t.locale = 'es' "
                    "AND p.is_available AND t.embedding IS NULL"
                )
            )

            assert pending == 0, f"{pending} productos a la venta siguen sin indexar en es"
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
