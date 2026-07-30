"""Catálogo leído desde `posts`, la tabla que comparte con el sitio comida-justa.

Slice 3 de docs/features/catalogo-unificado.md. Sustituye a `PostgresProductRepository`, que
leía de la tabla `products`. El modelo de dominio `Product` no cambia: `orchestrator` y
`ProductSearcher` siguen recibiendo exactamente lo mismo, así que el cambio se detiene aquí.

Dos cosas que explican la forma del archivo:

- **SQL en crudo, no ORM.** La proyección necesita la traducción del idioma pedido (con
  respaldo), la primera imagen del post y el vendedor. Escribirlo con relaciones ORM obligaría a
  declarar un modelo `Post` completo para un caso de solo lectura.
- **El ranking no vive aquí.** Lo aporta la función `recommend_posts` de PostgreSQL, que el sitio
  también consume: una sola definición del boost comercial y del filtro por cercanía.
"""

import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import product as domain_models
from app.domain.models.seller import Seller
from app.domain.ports import repositories

DEFAULT_LOCALE = "es"

# Una fila por publicación: traducción del idioma pedido (con respaldo), primera imagen y vendedor.
#
# `category`/`sub_category` salen ya como **etiqueta visible**, no como la clave guardada. La clave
# (`alimentacion`) es lo que la base almacena, pero lo que consume el bot es texto para el modelo: el
# prompt agrupa por categoría y `_build_embedding_text` la escribe en el documento que se vectoriza.
# Mandar la clave metía `ALIMENTACION` en el prompt del LLM y desalineaba el texto del embedding
# respecto a comida-justa, que sí usa la etiqueta.
#
# Se resuelve aquí, en SQL, y no con una caché en memoria: son 14 filas indexadas por clave primaria,
# así que el JOIN es más barato que mantener un TTL coherente entre procesos. El `COALESCE` a tres
# niveles conserva la regla de siempre — sin traducción en el idioma pedido se usa la española, y sin
# ninguna se manda la clave cruda: mejor una palabra rara que perder la señal de categoría.
PROJECTION = """
    SELECT p.id                AS id,
           t.title             AS name,
           p.price             AS price,
           p.is_available      AS is_available,
           t.content           AS description,
           COALESCE(ct.label,  ct_es.label,  p.category)     AS category,
           COALESCE(cst.label, cst_es.label, p.sub_category) AS sub_category,
           t.tags              AS tags,
           p.external_url      AS product_url,
           m.url               AS image_url,
           p.seller_id         AS seller_id,
           s.name              AS seller_name,
           s.category          AS seller_category,
           s.phone             AS seller_phone,
           s.url               AS seller_url,
           s.logo_url          AS seller_logo_url,
           s.description       AS seller_description,
           s.has_membership    AS seller_has_membership,
           s.has_paid_ads      AS seller_has_paid_ads,
           s.created_at        AS seller_created_at
    FROM   posts p
    JOIN   LATERAL (
               SELECT DISTINCT ON (tr.post_id) tr.title, tr.content, tr.tags
               FROM   post_translations tr
               WHERE  tr.post_id = p.id
                 AND  tr.locale IN (:locale, :fallback_locale)
               ORDER  BY tr.post_id, (tr.locale = :locale) DESC
           ) t ON TRUE
    LEFT   JOIN LATERAL (
               SELECT pm.url
               FROM   post_media pm
               WHERE  pm.post_id = p.id
               ORDER  BY pm.sort_order
               LIMIT  1
           ) m ON TRUE
    LEFT   JOIN sellers s ON s.id = p.seller_id
    LEFT   JOIN category_translations ct
               ON ct.category_key = p.category AND ct.locale = :locale
    LEFT   JOIN category_translations ct_es
               ON ct_es.category_key = p.category AND ct_es.locale = :fallback_locale
    LEFT   JOIN category_translations cst
               ON cst.category_key = p.sub_category AND cst.locale = :locale
    LEFT   JOIN category_translations cst_es
               ON cst_es.category_key = p.sub_category AND cst_es.locale = :fallback_locale
    WHERE  p.kind = 'producto'
"""


def _vector_literal(embedding: list[float]) -> str:
    """pgvector acepta el literal `[a,b,c]`; se pasa como parámetro, nunca interpolado."""
    return "[" + ",".join(repr(float(value)) for value in embedding) + "]"


class PostgresPostProductRepository(repositories.ProductRepository):
    def __init__(self, session: AsyncSession, locale: str = DEFAULT_LOCALE):
        self.session = session
        self.locale = locale

    def _to_domain(self, row: Any) -> domain_models.Product:
        seller = None
        if row.seller_id:
            seller = Seller(
                id=row.seller_id,
                name=row.seller_name,
                category=row.seller_category,
                phone=row.seller_phone,
                url=row.seller_url,
                logo_url=row.seller_logo_url,
                description=row.seller_description,
                has_membership=row.seller_has_membership,
                has_paid_ads=row.seller_has_paid_ads,
                created_at=row.seller_created_at,
            )

        return domain_models.Product(
            id=uuid.UUID(row.id),
            name=row.name,
            price=row.price,
            is_available=row.is_available,
            description=row.description,
            image_url=row.image_url,
            product_url=row.product_url,
            category=row.category or "general",
            sub_category=row.sub_category,
            tags=list(row.tags or []),
            metadata={},
            # El vector no se sube a memoria: nadie lo consume fuera de la búsqueda, que ya
            # ocurre dentro de PostgreSQL.
            embedding=None,
            seller_id=row.seller_id,
            seller=seller,
        )

    def _locales(self) -> dict[str, str]:
        return {"locale": self.locale, "fallback_locale": DEFAULT_LOCALE}

    async def _fetch(self, sql: str, params: dict[str, Any]) -> list[domain_models.Product]:
        result = await self.session.execute(text(sql), {**self._locales(), **params})
        return [self._to_domain(row) for row in result]

    async def get_all(self) -> list[domain_models.Product]:
        return await self._fetch(f"{PROJECTION} AND p.is_available", {})

    async def get_by_id(self, product_id: uuid.UUID) -> domain_models.Product | None:
        rows = await self._fetch(
            f"{PROJECTION} AND p.id = :product_id", {"product_id": str(product_id)}
        )
        return rows[0] if rows else None

    async def get_by_category(self, category: str) -> list[domain_models.Product]:
        """Filtra por una rama del catálogo, no por una clave suelta.

        `category_subtree_keys` devuelve la clave pedida más sus hijas activas, así que
        `alimentacion` trae todo el catálogo de alimentación y `jugos` trae solo jugos. Con la
        jerarquía sin modelar esto era indistinguible —todo era `alimentacion`—; ahora "categoría"
        significa rama, y un mismo parámetro sirve para los dos niveles.
        """
        return await self._fetch(
            f"""{PROJECTION}
              AND p.is_available
              AND EXISTS (
                    SELECT 1 FROM category_subtree_keys(:category) k
                    WHERE  k.key IN (p.category, p.sub_category)
                  )
            """,
            {"category": category},
        )

    async def search_by_text(self, query: str, limit: int = 20) -> list[domain_models.Product]:
        """Coincidencia literal, con las categorías buscadas por su nombre visible.

        Antes se comparaba `p.category ILIKE :pattern`, es decir la frase del usuario contra la
        **clave**: `panadería` no encontraba nada porque el acento bastaba para no coincidir con
        `panaderia`. `category_keys_matching` compara contra las etiquetas de cualquier idioma y
        contra los alias, todo normalizado, de modo que `panadería`, `bakery` y `pan` llegan a la
        misma rama.
        """
        if not query or not query.strip():
            return await self._fetch(f"{PROJECTION} AND p.is_available LIMIT :limit", {"limit": limit})

        return await self._fetch(
            f"""{PROJECTION}
              AND p.is_available
              AND (
                    t.title ILIKE :pattern
                    OR t.content ILIKE :pattern
                    OR EXISTS (
                         SELECT 1 FROM category_keys_matching(:query) k
                         WHERE  k.key IN (p.category, p.sub_category)
                       )
                  )
            LIMIT :limit
            """,
            {"pattern": f"%{query}%", "query": query, "limit": limit},
        )

    async def _recommend(
        self,
        embedding: list[float],
        pool_size: int,
        final_limit: int,
        threshold: float | None,
        exclude_ids: list[uuid.UUID] | None,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_m: int | None = None,
    ) -> list[domain_models.Product]:
        params = {
            "embedding": _vector_literal(embedding),
            "threshold": threshold,
            "pool_size": pool_size,
            "final_limit": final_limit,
            "latitude": latitude,
            "longitude": longitude,
            "radius_m": radius_m,
            "exclude_ids": [str(value) for value in exclude_ids] if exclude_ids else None,
        }

        # `recommend_posts` aplica el boost comercial y el recorte final; aquí solo se hidrata.
        return await self._fetch(
            f"""
            WITH picked AS (
                SELECT r.post_id
                FROM recommend_posts(
                    CAST(:embedding AS vector), :locale, :fallback_locale, :threshold,
                    :pool_size, :final_limit,
                    :membership_boost, :ads_boost,
                    :latitude, :longitude, :radius_m, CAST(:exclude_ids AS text[])
                ) r
            )
            {PROJECTION} AND p.id IN (SELECT post_id FROM picked)
            """,
            {
                **params,
                "membership_boost": self._settings().SELLER_MEMBERSHIP_BOOST,
                "ads_boost": self._settings().SELLER_ADS_BOOST,
            },
        )

    @staticmethod
    def _settings():
        from app.core.config import get_settings

        return get_settings()

    async def search_semantic(
        self,
        embedding: list[float],
        pool_size: int = 20,
        final_limit: int = 5,
        threshold: float | None = None,
        exclude_ids: list[uuid.UUID] | None = None,
    ) -> list[domain_models.Product]:
        return await self._recommend(
            embedding, pool_size, final_limit, threshold, exclude_ids
        )

    async def search_semantic_near(
        self,
        embedding: list[float],
        latitude: float,
        longitude: float,
        radius_m: int = 10000,
        pool_size: int = 20,
        final_limit: int = 5,
        threshold: float | None = None,
        exclude_ids: list[uuid.UUID] | None = None,
    ) -> list[domain_models.Product]:
        return await self._recommend(
            embedding,
            pool_size,
            final_limit,
            threshold,
            exclude_ids,
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_m,
        )

    async def create(self, product: domain_models.Product) -> domain_models.Product:
        raise NotImplementedError(
            "El catálogo se publica desde comida-justa (/publicar), que es dueño de `posts`. "
            "El bot solo lee."
        )

    async def update(self, product: domain_models.Product) -> domain_models.Product:
        raise NotImplementedError(
            "El catálogo se edita desde comida-justa, que es dueño de `posts`. El bot solo lee."
        )
