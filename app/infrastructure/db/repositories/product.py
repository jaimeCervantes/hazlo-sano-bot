import uuid

from geoalchemy2.types import Geography
from sqlalchemy import case, cast, select
from sqlalchemy import func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.config import get_settings
from app.domain.models import product as domain_models
from app.domain.ports import repositories
from app.infrastructure.db.models import branch as branch_models
from app.infrastructure.db.models import product as db_models
from app.infrastructure.db.models import seller as seller_models


class PostgresProductRepository(repositories.ProductRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    def _to_domain(self, p: db_models.Product) -> domain_models.Product:
        seller_domain = None
        if p.seller:
            from app.domain.models.seller import Seller

            seller_domain = Seller(
                id=p.seller.id,
                name=p.seller.name,
                category=p.seller.category,
                phone=p.seller.phone,
                url=p.seller.url,
                logo_url=p.seller.logo_url,
                description=p.seller.description,
                has_membership=p.seller.has_membership,
                has_paid_ads=p.seller.has_paid_ads,
                created_at=p.seller.created_at,
            )

        return domain_models.Product(
            id=p.id,
            name=p.name,
            price=p.price,
            is_available=p.is_available,
            description=p.description,
            image_url=p.image_url,
            product_url=p.product_url,
            category=p.category,
            sub_category=p.sub_category,
            tags=p.tags or [],
            metadata=p.metadata_info or {},
            embedding=p.embedding,
            seller_id=p.seller_id,
            seller=seller_domain,
        )

    async def get_all(self) -> list[domain_models.Product]:
        result = await self.session.execute(
            select(db_models.Product)
            .options(joinedload(db_models.Product.seller))
            .where(db_models.Product.is_available)
        )
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]

    async def get_by_id(self, product_id: uuid.UUID) -> domain_models.Product | None:
        result = await self.session.execute(
            select(db_models.Product)
            .options(joinedload(db_models.Product.seller))
            .where(db_models.Product.id == product_id)
        )
        db_product = result.scalar_one_or_none()
        if db_product:
            return self._to_domain(db_product)
        return None

    async def get_by_category(self, category: str) -> list[domain_models.Product]:
        result = await self.session.execute(
            select(db_models.Product)
            .options(joinedload(db_models.Product.seller))
            .where(db_models.Product.category == category, db_models.Product.is_available)
        )
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]

    async def search_by_text(self, query: str, limit: int = 20) -> list[domain_models.Product]:
        from sqlalchemy import or_

        # Si el query está vacío, devolvemos algunos productos aleatorios o recientes disponibles
        if not query or not query.strip():
            result = await self.session.execute(
                select(db_models.Product)
                .options(joinedload(db_models.Product.seller))
                .where(db_models.Product.is_available)
                .limit(limit)
            )
            return [self._to_domain(p) for p in result.scalars().all()]

        search_pattern = f"%{query}%"

        stmt = (
            select(db_models.Product)
            .options(joinedload(db_models.Product.seller))
            .where(
                db_models.Product.is_available,
                or_(
                    db_models.Product.name.ilike(search_pattern),
                    db_models.Product.description.ilike(search_pattern),
                    db_models.Product.category.ilike(search_pattern),
                ),
            )
            .limit(limit)
        )

        result = await self.session.execute(stmt)
        return [self._to_domain(p) for p in result.scalars().all()]

    async def create(self, product: domain_models.Product) -> domain_models.Product:
        db_product = db_models.Product(
            id=product.id,
            name=product.name,
            price=product.price,
            is_available=product.is_available,
            description=product.description,
            image_url=product.image_url,
            product_url=product.product_url,
            category=product.category,
            sub_category=product.sub_category,
            tags=product.tags,
            metadata_info=product.metadata,
            embedding=product.embedding,
            seller_id=product.seller_id,
        )
        self.session.add(db_product)
        await self.session.flush()
        return self._to_domain(db_product)

    async def update(self, product: domain_models.Product) -> domain_models.Product:
        result = await self.session.execute(select(db_models.Product).where(db_models.Product.id == product.id))
        db_product = result.scalar_one_or_none()
        if db_product:
            db_product.name = product.name
            db_product.price = product.price
            db_product.is_available = product.is_available
            db_product.description = product.description
            db_product.image_url = product.image_url
            db_product.product_url = product.product_url
            db_product.category = product.category
            db_product.sub_category = product.sub_category
            db_product.tags = product.tags
            db_product.metadata_info = product.metadata
            db_product.embedding = product.embedding
            db_product.seller_id = product.seller_id
            await self.session.flush()
            return self._to_domain(db_product)
        raise ValueError(f"Product with id {product.id} not found")

    async def search_semantic(
        self,
        embedding: list[float],
        pool_size: int = 20,
        final_limit: int = 5,
        threshold: float | None = None,
        exclude_ids: list[uuid.UUID] | None = None,
    ) -> list[domain_models.Product]:
        """Fetch a pool of candidates using vector similarity, then shuffle with priority boost in SQL.

        Algorithm:
            1. CTE ``candidate_pool``: selects the *pool_size* closest products
               by cosine distance (pgvector ``<=>``), joining sellers for boost flags.
            2. Shuffled selection: re-ranks the pool using
               ``CASE(membership)*0.15 + CASE(ads)*0.10 + RANDOM()`` and picks *final_limit*.
            3. Final fetch: loads full Product rows for the winning IDs.

        Args:
            embedding: Query vector (same dimension as ``products.embedding``).
            pool_size: How many nearest candidates to consider (default 20).
            final_limit: How many products to return after priority shuffle (default 5).
            threshold: Max cosine distance; ``None`` disables the filter.
            exclude_ids: Product UUIDs to skip (e.g. already shown).

        Equivalent raw PostgreSQL::

            WITH candidate_pool AS (
                SELECT p.id, s.has_membership, s.has_paid_ads,
                       (p.embedding <=> $1) AS cosine_dist
                FROM   products p
                JOIN   sellers  s ON p.seller_id = s.id
                WHERE  p.is_available = TRUE
                  AND  ($5 IS NULL OR p.id != ALL($5))   -- exclude_ids
                  AND  ($4 IS NULL OR (p.embedding <=> $1) < $4)  -- threshold
                ORDER  BY cosine_dist
                LIMIT  $2                                 -- pool_size
            )
            SELECT p.*
            FROM   products p
            WHERE  p.id IN (
                SELECT cp.id
                FROM   candidate_pool cp
                ORDER  BY (CASE WHEN cp.has_membership THEN 0.15 ELSE 0.0 END)
                        + (CASE WHEN cp.has_paid_ads   THEN 0.10 ELSE 0.0 END)
                        + RANDOM()
                        DESC
                LIMIT  $3                                 -- final_limit
            );

        Requires extensions: ``pgvector`` (``CREATE EXTENSION vector``).
        """
        cosine_dist = db_models.Product.embedding.cosine_distance(embedding)

        # 1. Candidate Pool CTE
        pool_stmt = (
            select(
                db_models.Product.id,
                seller_models.Seller.has_membership,
                seller_models.Seller.has_paid_ads,
                cosine_dist.label("cosine_dist"),
            )
            .join(seller_models.Seller, db_models.Product.seller_id == seller_models.Seller.id)
            .where(db_models.Product.is_available)
        )

        if exclude_ids:
            pool_stmt = pool_stmt.where(db_models.Product.id.not_in(exclude_ids))

        if threshold is not None:
            pool_stmt = pool_stmt.where(cosine_dist < threshold)

        pool_stmt = pool_stmt.order_by(cosine_dist).limit(pool_size)
        pool_cte = pool_stmt.cte("candidate_pool")

        # 2. Shuffled Selection
        # Boost formula: (membership * 0.6) + (ads * 0.4) + RANDOM()
        settings = get_settings()
        priority_score = (
            case((pool_cte.c.has_membership, settings.SELLER_MEMBERSHIP_BOOST), else_=0.0)
            + case((pool_cte.c.has_paid_ads, settings.SELLER_ADS_BOOST), else_=0.0)
            + sa_func.random()
        )

        final_ids_stmt = select(pool_cte.c.id).order_by(priority_score.desc()).limit(final_limit)

        # 3. Final Fetch
        result = await self.session.execute(
            select(db_models.Product)
            .options(joinedload(db_models.Product.seller))
            .where(db_models.Product.id.in_(final_ids_stmt))
        )
        db_products = result.scalars().all()

        # Re-map to domain (ordering might be lost in the 'in_' clause, but we wanted random anyway)
        return [self._to_domain(p) for p in db_products]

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
        """Filter to nearby sellers, fetch a pool, then shuffle with priority boost in SQL.

        Algorithm:
            1. CTE ``nearby_pool``: joins products → sellers → branches, filters
               branches within *radius_m* meters of the user's coordinates using
               PostGIS ``ST_DWithin``, then ranks by cosine distance (pgvector ``<=>``)
               and keeps the top *pool_size* (``DISTINCT`` avoids duplicates when a
               seller has multiple branches in range).
            2. Shuffled selection: re-ranks using
               ``CASE(membership)*0.15 + CASE(ads)*0.10 + RANDOM()`` and picks *final_limit*.
            3. Final fetch: loads full Product rows for the winning IDs.

        Args:
            embedding: Query vector (same dimension as ``products.embedding``).
            latitude: User's latitude in decimal degrees.
            longitude: User's longitude in decimal degrees.
            radius_m: Search radius in meters (default 10 000).
            pool_size: How many nearest candidates to consider (default 20).
            final_limit: How many products to return after priority shuffle (default 5).
            threshold: Max cosine distance; ``None`` disables the filter.
            exclude_ids: Product UUIDs to skip (e.g. already shown).

        Equivalent raw PostgreSQL::

            WITH nearby_pool AS (
                SELECT DISTINCT
                       p.id, s.has_membership, s.has_paid_ads,
                       (p.embedding <=> $1) AS cosine_dist
                FROM   products p
                JOIN   sellers  s ON p.seller_id = s.id
                JOIN   branches b ON b.seller_id = s.id
                WHERE  p.is_available = TRUE
                  AND  ST_DWithin(
                           b.location,
                           ST_MakePoint($2, $3)::geography,
                           $4                             -- radius_m
                       )
                  AND  ($8 IS NULL OR p.id != ALL($8))   -- exclude_ids
                  AND  ($7 IS NULL OR (p.embedding <=> $1) < $7)  -- threshold
                ORDER  BY cosine_dist
                LIMIT  $5                                 -- pool_size
            )
            SELECT p.*
            FROM   products p
            WHERE  p.id IN (
                SELECT np.id
                FROM   nearby_pool np
                ORDER  BY (CASE WHEN np.has_membership THEN 0.15 ELSE 0.0 END)
                        + (CASE WHEN np.has_paid_ads   THEN 0.10 ELSE 0.0 END)
                        + RANDOM()
                        DESC
                LIMIT  $6                                 -- final_limit
            );

        Requires extensions: ``pgvector`` (``CREATE EXTENSION vector``),
        ``postgis`` (``CREATE EXTENSION postgis``).
        """
        user_point = sa_func.ST_MakePoint(longitude, latitude)
        cosine_dist = db_models.Product.embedding.cosine_distance(embedding)

        # 1. Candidate Pool CTE (Nearby + Semantic)
        pool_stmt = (
            select(
                db_models.Product.id,
                seller_models.Seller.has_membership,
                seller_models.Seller.has_paid_ads,
                cosine_dist.label("cosine_dist"),
            )
            .join(seller_models.Seller, db_models.Product.seller_id == seller_models.Seller.id)
            .join(branch_models.Branch, branch_models.Branch.seller_id == seller_models.Seller.id)
            .where(
                db_models.Product.is_available,
                sa_func.ST_DWithin(
                    branch_models.Branch.location,
                    cast(user_point, Geography),
                    radius_m,
                ),
            )
            .distinct()
        )

        if exclude_ids:
            pool_stmt = pool_stmt.where(db_models.Product.id.not_in(exclude_ids))

        if threshold is not None:
            pool_stmt = pool_stmt.where(cosine_dist < threshold)

        pool_stmt = pool_stmt.order_by(cosine_dist).limit(pool_size)
        pool_cte = pool_stmt.cte("nearby_pool")

        # 2. Shuffled Selection
        settings = get_settings()
        priority_score = (
            case((pool_cte.c.has_membership, settings.SELLER_MEMBERSHIP_BOOST), else_=0.0)
            + case((pool_cte.c.has_paid_ads, settings.SELLER_ADS_BOOST), else_=0.0)
            + sa_func.random()
        )

        final_ids_stmt = select(pool_cte.c.id).order_by(priority_score.desc()).limit(final_limit)

        # 3. Final Fetch
        result = await self.session.execute(
            select(db_models.Product)
            .options(joinedload(db_models.Product.seller))
            .where(db_models.Product.id.in_(final_ids_stmt))
        )
        db_products = result.scalars().all()

        return [self._to_domain(p) for p in db_products]
