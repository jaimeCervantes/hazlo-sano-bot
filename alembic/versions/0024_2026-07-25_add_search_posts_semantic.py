"""Baja el ranking semántico a dos funciones SQL sobre `posts`

Slice 3 de docs/features/catalogo-unificado.md (repo comida-justa). El ranking del chatbot no
es código Python: es una consulta con pgvector, un JOIN a `sellers` para el boost comercial y
PostGIS para el radio. Al bajarla a la base, el bot y el sitio comparten exactamente la misma
lógica sin que ninguno dependa del otro por HTTP.

Se separan en dos funciones a propósito:

- `search_posts_semantic` devuelve el *candidate pool* ordenado por distancia coseno. Es
  determinista, y por eso es lo que compara el golden de recomendaciones.
- `recommend_posts` aplica encima el boost comercial (`membership`/`ads`) más `RANDOM()` y
  recorta al límite final. Aquí vive la parte no determinista, aislada.

El `locale` cae al idioma por defecto cuando falta la traducción pedida: `DISTINCT ON` con un
orden que prefiere el idioma solicitado y, si no existe, se queda con el de respaldo.

Revision ID: 0024_2026_07_25
Revises: 0023_2026_07_25
Create Date: 2026-07-25 00:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0024_2026_07_25"
down_revision: str | None = "0023_2026_07_25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SEARCH_POSTS_SEMANTIC = """
CREATE OR REPLACE FUNCTION search_posts_semantic(
    query_embedding  vector(768),
    p_locale         text    DEFAULT 'es',
    p_fallback_locale text   DEFAULT 'es',
    p_threshold      double precision DEFAULT NULL,
    p_pool_size      integer DEFAULT 20,
    p_latitude       double precision DEFAULT NULL,
    p_longitude      double precision DEFAULT NULL,
    p_radius_m       integer DEFAULT NULL,
    p_exclude_ids    text[]  DEFAULT NULL
)
RETURNS TABLE (
    post_id        text,
    locale         text,
    cosine_dist    double precision,
    has_membership boolean,
    has_paid_ads   boolean
)
LANGUAGE sql
STABLE
AS $$
    WITH translation AS (
        -- Una fila por post: la traducción del idioma pedido y, si no existe, la de respaldo.
        SELECT DISTINCT ON (t.post_id)
               t.post_id, t.locale, t.embedding
        FROM   post_translations t
        WHERE  t.embedding IS NOT NULL
          AND  t.locale IN (p_locale, p_fallback_locale)
        ORDER  BY t.post_id, (t.locale = p_locale) DESC
    )
    SELECT p.id,
           tr.locale,
           (tr.embedding <=> query_embedding)::double precision AS cosine_dist,
           s.has_membership,
           s.has_paid_ads
    FROM   posts p
    JOIN   translation tr ON tr.post_id = p.id
    JOIN   sellers s      ON s.id = p.seller_id
    WHERE  p.kind = 'producto'
      AND  p.is_available
      AND  (p_exclude_ids IS NULL OR p.id <> ALL (p_exclude_ids))
      AND  (p_threshold IS NULL OR (tr.embedding <=> query_embedding) < p_threshold)
      AND  (
             p_latitude IS NULL OR p_longitude IS NULL OR p_radius_m IS NULL
             OR EXISTS (
                  SELECT 1
                  FROM   branches b
                  WHERE  b.seller_id = s.id
                    AND  ST_DWithin(
                           b.location,
                           ST_SetSRID(ST_MakePoint(p_longitude, p_latitude), 4326)::geography,
                           p_radius_m
                         )
             )
           )
    ORDER  BY cosine_dist
    LIMIT  p_pool_size;
$$;
"""

RECOMMEND_POSTS = """
CREATE OR REPLACE FUNCTION recommend_posts(
    query_embedding   vector(768),
    p_locale          text    DEFAULT 'es',
    p_fallback_locale text    DEFAULT 'es',
    p_threshold       double precision DEFAULT NULL,
    p_pool_size       integer DEFAULT 20,
    p_final_limit     integer DEFAULT 3,
    p_membership_boost double precision DEFAULT 0.15,
    p_ads_boost       double precision DEFAULT 0.10,
    p_latitude        double precision DEFAULT NULL,
    p_longitude       double precision DEFAULT NULL,
    p_radius_m        integer DEFAULT NULL,
    p_exclude_ids     text[]  DEFAULT NULL
)
RETURNS TABLE (post_id text, cosine_dist double precision)
LANGUAGE sql
VOLATILE
AS $$
    SELECT pool.post_id, pool.cosine_dist
    FROM   search_posts_semantic(
               query_embedding, p_locale, p_fallback_locale, p_threshold, p_pool_size,
               p_latitude, p_longitude, p_radius_m, p_exclude_ids
           ) AS pool
    ORDER  BY (CASE WHEN pool.has_membership THEN p_membership_boost ELSE 0.0 END)
            + (CASE WHEN pool.has_paid_ads   THEN p_ads_boost        ELSE 0.0 END)
            + RANDOM() DESC
    LIMIT  p_final_limit;
$$;
"""


def upgrade() -> None:
    op.execute(SEARCH_POSTS_SEMANTIC)
    op.execute(RECOMMEND_POSTS)


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS recommend_posts(vector, text, text, double precision, integer, integer, double precision, double precision, double precision, double precision, integer, text[]);"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS search_posts_semantic(vector, text, text, double precision, integer, double precision, double precision, integer, text[]);"
    )
