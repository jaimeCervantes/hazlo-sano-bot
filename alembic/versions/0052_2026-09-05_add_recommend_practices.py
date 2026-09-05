"""Recomendar practicas: lo que el bot no podia contestar

Slice 3 de comida-justa: docs/features/wellbeing/027-2026-09-04-base-de-datos-de-practicas.md

EL PROBLEMA, MEDIDO
───────────────────────────────────────────────────────────────────────────────
Los `product_related_intents` de `app/use_cases/messages/orchestrator.py` SON los
cuatro pilares, y 69 de las 92 sesiones de `product_recommendations` pidieron uno:

    Natural and nutritious food          48
    Find product or service              23
    Sleep and rest                       13
    Conscious movement and exercise       7
    Emotional and psychological health    1

En las 69 lo único que este backend supo hacer fue una búsqueda semántica de
productos. Su instrucción de sistema —5194 caracteres en la tabla `prompts`— le
ordena apoyarse en conocimiento científico, y no tenía ni un estudio a mano: los
116 DOIs curados vivían en un array de TypeScript del otro repositorio.

Desde las migraciones 0049-0051 sí los tiene, junto a 45 prácticas con su ancla,
su versión mínima, su advertencia y su evidencia. Esta función es la puerta.

QUE HACE, Y QUE NO
───────────────────────────────────────────────────────────────────────────────
Espejo de `recommend_posts` (0024/0025) con una diferencia que es de producto y no
de SQL: **no hay boost comercial**. `recommend_posts` multiplica por membresía y
por anuncios pagados porque ordena un catálogo, y eso es legítimo cuando lo que se
ofrece está en venta.

Una práctica no está en venta. Aplicarle la puja de membresías sería vender
consejo de salud al mejor postor, y no hay una versión suave de eso. Por eso esta
función no toca `sellers` ni recibe pesos: ordena por distancia coseno y nada más.

Tampoco filtra por cercanía. Dónde vives decide qué se te puede recomendar
comprar; no decide si te conviene atenuar la casa antes de dormir.

EL PILAR ES UN FILTRO OPCIONAL, NO UNA CONDICION
───────────────────────────────────────────────────────────────────────────────
`p_pillar_key` nulo busca en las 45. Con un pilar, sólo entre las que le sirven —y
sirven, no pertenecen: la unión es `practice_pillars`, que es N:N, así que
respirar despacio aparece tanto si la intención fue «Sleep and rest» como si fue
«Emotional and psychological health». Está escrita una vez y responde a las dos.

QUE SE DEVUELVE
───────────────────────────────────────────────────────────────────────────────
Sólo `practice_id`, `locale` y la distancia. La hidratación —título, ancla,
mínimo, advertencia, estudios— la hace quien llama, igual que con `recommend_posts`.
Meter el texto aquí obligaría a versionar la función cada vez que el catálogo gane
una columna.

Revision ID: 0052_2026_09_05
Revises: 0051_2026_09_05
Create Date: 2026-09-05

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0052_2026_09_05"
down_revision: str | None = "0051_2026_09_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


RECOMMEND_PRACTICES = """
CREATE OR REPLACE FUNCTION recommend_practices(
    query_embedding   vector(768),
    p_locale          text    DEFAULT 'es',
    p_fallback_locale text    DEFAULT 'es',
    p_pillar_key      text    DEFAULT NULL,
    p_threshold       double precision DEFAULT NULL,
    p_final_limit     integer DEFAULT 3,
    p_exclude_keys    text[]  DEFAULT NULL
)
RETURNS TABLE (
    practice_id   uuid,
    practice_key  text,
    locale        text,
    cosine_dist   double precision
)
LANGUAGE sql
STABLE
AS $$
    WITH translation AS (
        SELECT DISTINCT ON (t.practice_id)
               t.practice_id, t.locale, t.embedding
        FROM   practice_translations t
        WHERE  t.embedding IS NOT NULL
          AND  t.locale IN (p_locale, p_fallback_locale)
        ORDER  BY t.practice_id, (t.locale = p_locale) DESC
    )
    SELECT p.id,
           p.key,
           tr.locale,
           (tr.embedding <=> query_embedding)::double precision AS cosine_dist
    FROM   practices p
    JOIN   translation tr ON tr.practice_id = p.id
    WHERE  p.status = 'published'
      AND  (p_exclude_keys IS NULL OR p.key <> ALL (p_exclude_keys))
      AND  (p_threshold IS NULL OR (tr.embedding <=> query_embedding) < p_threshold)
      AND  (
             p_pillar_key IS NULL
             OR EXISTS (
                  SELECT 1
                  FROM   practice_pillars pp
                  WHERE  pp.practice_id = p.id
                    AND  pp.pillar_key = p_pillar_key
             )
           )
    ORDER  BY cosine_dist
    LIMIT  p_final_limit;
$$;
"""

DROP = (
    "DROP FUNCTION IF EXISTS recommend_practices("
    "vector, text, text, text, double precision, integer, text[]);"
)


def upgrade() -> None:
    op.execute(RECOMMEND_PRACTICES)


def downgrade() -> None:
    op.execute(DROP)
