"""Captura/verifica el golden de recomendaciones sobre el catálogo unificado (`posts`).

**Por qué cambió de fuente.** Este golden nació en julio 2026 (slice 3 de
`docs/features/catalogo-unificado.md`, repo comida-justa) para demostrar, una sola vez, que
migrar el catálogo de `products` a `posts` no alteraba el ranking. Esa tabla `products` ya no
existe en la base — se dio de baja después de la migración —, así que esa comparación ya no es
posible ni falta: ya se probó entonces. Lo que sigue siendo útil es congelar el *candidate pool*
de `search_posts_semantic()` para las mismas consultas que ya trackeaba el golden, y detectar si
algo (una migración, un reindexado, una edición de contenido) altera ese orden más adelante. Por
eso ahora `posts`/`post_translations` es la única fuente, tanto para capturar como para verificar.

Qué se congela y por qué:

- **El candidate pool, no la selección final.** El ranking final aplica
  `membership*0.15 + ads*0.10 + RANDOM()`, así que no es determinista y compararlo sería una
  prueba intermitente. El pool —los más cercanos por distancia coseno— sí es determinista.
- **Las mismas consultas que ya vivían en el golden.** Cada consulta es el embedding ya guardado
  de uno de los productos heredados; no se recalculan desde cero para no ampliar en silencio qué
  productos quedan protegidos por esta prueba.

Uso:
    uv run python scripts/capture_search_golden.py            # graba el golden desde `posts`
    uv run python scripts/capture_search_golden.py --verify   # compara el estado actual contra el golden guardado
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

# La función SQL que consumen el bot y el sitio. Se congela/verifica la función misma, no una
# consulta equivalente escrita a mano: lo que se prueba tiene que ser lo que corre.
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


async def collect(query_ids: list[str], threshold: float, pool_size: int) -> dict:
    result = {}

    async with engine.connect() as conn:
        for qid in query_ids:
            rows = await conn.execute(POSTS_POOL_SQL, {"qid": qid, "threshold": threshold, "pool_size": pool_size})
            result[qid] = [{"id": row.id, "dist": round(float(row.dist), 9)} for row in rows]

    return result


def _tracked_query_ids() -> list[str]:
    """Las consultas que ya vivían en el golden — los productos heredados que se protegen.

    Se recapturan las mismas, no unas nuevas: este script actualiza el golden existente, no
    decide qué productos merecen quedar congelados.
    """
    if not GOLDEN_PATH.exists():
        raise SystemExit(
            f"No existe {GOLDEN_PATH} todavía; este script recaptura el golden existente, no "
            "arranca uno nuevo desde cero."
        )
    return list(json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))["pools"].keys())


async def main() -> None:
    settings = get_settings()
    threshold = settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD
    pool_size = settings.RECOMMENDATION_POOL_SIZE
    verify = "--verify" in sys.argv[1:]

    ids = _tracked_query_ids()
    print(f"{len(ids)} consultas trackeadas; threshold={threshold}, pool_size={pool_size}")

    if not verify:
        golden = await collect(ids, threshold, pool_size)
        GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN_PATH.write_text(
            json.dumps(
                {
                    "source": "posts",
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

    saved = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    actual = await collect(list(saved["pools"].keys()), saved["threshold"], saved["pool_size"])

    mismatches = []
    for qid, expected_rows in saved["pools"].items():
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

    print(f"\nOK: las {len(saved['pools'])} consultas devuelven el mismo pool, en el mismo orden.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
