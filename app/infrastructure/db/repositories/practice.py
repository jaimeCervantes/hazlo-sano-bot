import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.practice import Practice, Study
from app.domain.ports.repositories import PracticeRepository

logger = logging.getLogger(__name__)

# Cuántos estudios se citan por práctica. Tres es lo que cabe en un mensaje sin convertirlo en una
# bibliografía; el resto está en la página del pilar.
_MAX_STUDIES = 3


def _vector_literal(embedding: list[float]) -> str:
    """Igual que en `post_product.py`: pgvector espera `[a,b,c]`, no un array de Postgres."""
    return "[" + ",".join(repr(float(value)) for value in embedding) + "]"


class PostgresPracticeRepository(PracticeRepository):
    """El catálogo de prácticas que administra comida-justa, leído desde aquí.

    **Este backend es lector, no dueño.** Las prácticas, sus traducciones y sus embeddings los
    siembra el sitio (`pnpm run seed:practice-catalog` y `backfill:practice-embeddings`); aquí sólo
    se consultan. Escribir el catálogo desde los dos lados sería una carrera sin árbitro.
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def pillar_for_intent(self, intent: str) -> str | None:
        """De la intención que emite el resolutor al pilar, con un JOIN y no con un `if`.

        La equivalencia vivía en tres sitios que no se conocían: la lista de literales del
        orquestador, la enumeración dentro del prompt de la tabla `prompts`, y otra lista en el
        repositorio del sitio. Desde la migración 0049 la afirma `pillars.bot_intent`, una sola vez.
        """
        result = await self.session.execute(
            text("SELECT key FROM pillars WHERE bot_intent = :intent"),
            {"intent": intent},
        )
        row = result.first()
        return str(row[0]) if row else None

    async def recommend(
        self,
        embedding: list[float],
        locale: str = "es",
        pillar_key: str | None = None,
        threshold: float | None = None,
        limit: int = 1,
        exclude_keys: list[str] | None = None,
    ) -> list[Practice]:
        """Las prácticas más cercanas a la consulta, ya hidratadas y con su evidencia.

        El orden lo decide `recommend_practices`, que **no aplica boost comercial**: una práctica no
        está en venta, y aplicarle la puja de membresías sería vender consejo de salud al mejor
        postor. Aquí sólo se hidrata, igual que `post_product._recommend` con `recommend_posts`.
        """
        result = await self.session.execute(
            text(
                """
                WITH picked AS (
                    SELECT r.practice_id, r.locale, r.cosine_dist
                    FROM recommend_practices(
                        CAST(:embedding AS vector), :locale, :fallback_locale,
                        :pillar_key, :threshold, :limit, CAST(:exclude_keys AS text[])
                    ) r
                )
                SELECT p.id, p.key,
                       (SELECT pp.pillar_key FROM practice_pillars pp
                         WHERE pp.practice_id = p.id AND pp.is_primary) AS pillar_key,
                       t.title, t.summary, t.cue, t.minimum, t.how_to, t.safety_note,
                       COALESCE(
                         (SELECT json_agg(row_to_json(s))
                          FROM (
                            SELECT st.doi, st.title, st.journal, st.year
                            FROM practice_studies ps
                            JOIN studies st ON st.id = ps.study_id
                            WHERE ps.practice_id = p.id
                            ORDER BY st.year DESC NULLS LAST
                            LIMIT :max_studies
                          ) s),
                         '[]'::json
                       ) AS studies,
                       picked.cosine_dist
                FROM picked
                JOIN practices p ON p.id = picked.practice_id
                JOIN practice_translations t
                  ON t.practice_id = p.id AND t.locale = picked.locale
                ORDER BY picked.cosine_dist
                """
            ),
            {
                "embedding": _vector_literal(embedding),
                "locale": locale,
                "fallback_locale": "es",
                "pillar_key": pillar_key,
                "threshold": threshold,
                "limit": limit,
                "exclude_keys": exclude_keys,
                "max_studies": _MAX_STUDIES,
            },
        )

        practices: list[Practice] = []
        for row in result.mappings():
            practices.append(
                Practice(
                    id=row["id"],
                    key=row["key"],
                    pillar_key=row["pillar_key"],
                    title=row["title"],
                    summary=row["summary"],
                    cue=row["cue"],
                    minimum=row["minimum"],
                    how_to=row["how_to"],
                    safety_note=row["safety_note"],
                    studies=[Study(**study) for study in (row["studies"] or [])],
                )
            )
        return practices
