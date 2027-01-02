"""Permite recomendar publicaciones que todavía no tienen vendedor

`search_posts_semantic` unía `sellers` con INNER JOIN, heredado de cuando el catálogo era del
restaurante y toda fila tenía `seller_id`. Con el catálogo unificado eso deja fuera justo lo que
la feature persigue: **lo que publica la gente desde el sitio**, que hoy no tiene perfil de
vendedor (llega en el slice 6). Hoy son 4 de 13 publicaciones de tipo producto.

Se pasa a LEFT JOIN y el boost comercial cae a `false` cuando no hay vendedor: sin perfil no hay
membresía ni anuncios pagados que impulsar, pero el producto sí compite por cercanía semántica.

El filtro geográfico no cambia de intención: una publicación sin vendedor no tiene sucursal, así
que sigue quedando fuera de la búsqueda por radio — no sabemos dónde está.

Revision ID: 0025_2026_07_25
Revises: 0024_2026_07_25
Create Date: 2026-07-25 00:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0025_2026_07_25"
down_revision: str | None = "0024_2026_07_25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SEARCH_WITH_OPTIONAL_SELLER = """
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
           COALESCE(s.has_membership, false),
           COALESCE(s.has_paid_ads, false)
    FROM   posts p
    JOIN   translation tr ON tr.post_id = p.id
    LEFT   JOIN sellers s ON s.id = p.seller_id
    WHERE  p.kind = 'producto'
      AND  p.is_available
      AND  (p_exclude_ids IS NULL OR p.id <> ALL (p_exclude_ids))
      AND  (p_threshold IS NULL OR (tr.embedding <=> query_embedding) < p_threshold)
      AND  (
             p_latitude IS NULL OR p_longitude IS NULL OR p_radius_m IS NULL
             OR EXISTS (
                  SELECT 1
                  FROM   branches b
                  WHERE  b.seller_id = p.seller_id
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

SEARCH_WITH_REQUIRED_SELLER = (
    SEARCH_WITH_OPTIONAL_SELLER.replace(
        "           COALESCE(s.has_membership, false),\n           COALESCE(s.has_paid_ads, false)",
        "           s.has_membership,\n           s.has_paid_ads",
    )
    .replace(
        "    LEFT   JOIN sellers s ON s.id = p.seller_id",
        "    JOIN   sellers s ON s.id = p.seller_id",
    )
    .replace(
        "                  WHERE  b.seller_id = p.seller_id",
        "                  WHERE  b.seller_id = s.id",
    )
)


def upgrade() -> None:
    op.execute(SEARCH_WITH_OPTIONAL_SELLER)


def downgrade() -> None:
    op.execute(SEARCH_WITH_REQUIRED_SELLER)
