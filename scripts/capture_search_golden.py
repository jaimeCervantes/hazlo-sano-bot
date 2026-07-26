"""Captura el golden de recomendaciones ANTES de mover la búsqueda a `posts`.

Slice 3 de `docs/features/catalogo-unificado.md` (repo comida-justa). El objetivo es poder
demostrar que el bot recomienda exactamente lo mismo después de cambiar de tabla.

Qué se congela y por qué:

- **El candidate pool, no la selección final.** El ranking final aplica
  `membership*0.15 + ads*0.10 + RANDOM()`, así que no es determinista y compararlo sería una
  prueba intermitente. El pool —los más cercanos por distancia coseno— sí es determinista, y es
  donde vive el riesgo real de la migración: que los vectores o el filtro cambien.
- **Cada producto es su propia consulta.** Se usa el embedding ya guardado como vector de
  consulta, en vez de pedirle uno nuevo a Gemini: no requiere API key, no cuesta y es
  reproducible bit a bit.

Uso:
    ./venv/Scripts/python scripts/capture_search_golden.py            # graba el golden
    ./venv/Scripts/python scripts/capture_search_golden.py --verify   # compara contra `posts`
"""

import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.infrastructure.database import engine  # noqa: E402

GOLDEN_PATH = Path(__file__).resolve().parents[1] / "tests" / "golden" / "search_golden.json"

# Fuente vieja: la tabla que lee el bot hoy.
LEGACY_POOL_SQL = text(
    """
    SELECT p.id::text AS id, (p.embedding <=> (SELECT embedding FROM products WHERE id = :qid)) AS dist
    FROM products p
    JOIN sellers s ON s.id = p.seller_id
    WHERE p.is_available
      AND p.embedding IS NOT NULL
      AND (p.embedding <=> (SELECT embedding FROM products WHERE id = :qid)) < :threshold
    ORDER BY dist
    LIMIT :pool_size
    """
)

# Fuente nueva: la función SQL que consumen el bot y el sitio. Se verifica la función misma,
# no una consulta equivalente escrita a mano: lo que se prueba tiene que ser lo que corre.
POSTS_POOL_SQL = text(
    """
    SELECT f.post_id AS id, f.cosine_dist AS dist
    FROM search_posts_semantic(
        (SELECT embedding FROM post_translations WHERE post_id = :qid AND locale = 'es'),
        'es', 'es', :threshold, :pool_size
    ) f
    ORDER BY f.cosine_dist
    """
)


async def collect(sql, query_ids: list[str], threshold: float, pool_size: int) -> dict:
    result = {}

    async with engine.connect() as conn:
        for qid in query_ids:
            rows = await conn.execute(
                sql, {"qid": qid, "threshold": threshold, "pool_size": pool_size}
            )
            result[qid] = [
                {"id": row.id, "dist": round(float(row.dist), 9)} for row in rows
            ]

    return result


async def query_ids() -> list[str]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT id::text AS id FROM products WHERE embedding IS NOT NULL ORDER BY name")
        )
        return [row.id for row in rows]


async def main() -> None:
    settings = get_settings()
    threshold = settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD
    pool_size = settings.RECOMMENDATION_POOL_SIZE
    verify = "--verify" in sys.argv[1:]

    ids = await query_ids()
    print(f"{len(ids)} productos con embedding; threshold={threshold}, pool_size={pool_size}")

    if not verify:
        golden = await collect(LEGACY_POOL_SQL, ids, threshold, pool_size)
        GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN_PATH.write_text(
            json.dumps(
                {
                    "source": "products",
                    "threshold": threshold,
                    "pool_size": pool_size,
                    "pools": golden,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        total = sum(len(v) for v in golden.values())
        print(f"Golden guardado en {GOLDEN_PATH} ({total} filas en {len(golden)} consultas).")
        await engine.dispose()
        return

    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    actual = await collect(
        POSTS_POOL_SQL, list(golden["pools"].keys()), golden["threshold"], golden["pool_size"]
    )

    mismatches = []
    for qid, expected_rows in golden["pools"].items():
        expected = [row["id"] for row in expected_rows]
        got = [row["id"] for row in actual.get(qid, [])]
        if expected != got:
            mismatches.append((qid, expected, got))

    if mismatches:
        print(f"\nFALLA: {len(mismatches)} consultas difieren:")
        for qid, expected, got in mismatches[:5]:
            print(f"  {qid}\n    esperado: {expected}\n    obtenido: {got}")
        await engine.dispose()
        sys.exit(1)

    print(f"\nOK: las {len(golden['pools'])} consultas devuelven el mismo pool, en el mismo orden.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
