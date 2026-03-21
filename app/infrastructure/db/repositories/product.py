import uuid

from geoalchemy2.types import Geography
from sqlalchemy import case, cast
from sqlalchemy import func as sa_func
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import product as domain_models
from app.domain.ports import repositories
from app.infrastructure.db.models import branch as branch_models
from app.infrastructure.db.models import product as db_models
from app.infrastructure.db.models import seller as seller_models
from app.core.config import get_settings


class PostgresProductRepository(repositories.ProductRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    def _to_domain(self, p: db_models.Product) -> domain_models.Product:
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
        )

    async def get_all(self) -> list[domain_models.Product]:
        result = await self.session.execute(select(db_models.Product).where(db_models.Product.is_available))
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]

    async def get_by_id(self, product_id: uuid.UUID) -> domain_models.Product | None:
        result = await self.session.execute(select(db_models.Product).where(db_models.Product.id == product_id))
        db_product = result.scalar_one_or_none()
        if db_product:
            return self._to_domain(db_product)
        return None

    async def get_by_category(self, category: str) -> list[domain_models.Product]:
        result = await self.session.execute(
            select(db_models.Product).where(db_models.Product.category == category, db_models.Product.is_available)
        )
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]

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
        """Fetch a pool of candidates using vector similarity, then shuffle with priority boost in SQL."""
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
            select(db_models.Product).where(db_models.Product.id.in_(final_ids_stmt))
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
        """Filter to nearby sellers, fetch a pool, then shuffle with priority boost in SQL."""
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
            select(db_models.Product).where(db_models.Product.id.in_(final_ids_stmt))
        )
        db_products = result.scalars().all()

        return [self._to_domain(p) for p in db_products]
