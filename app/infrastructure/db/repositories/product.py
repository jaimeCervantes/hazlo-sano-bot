import uuid
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func as sa_func
from geoalchemy2.types import Geography
from app.domain.ports import repositories
from app.domain.models import product as domain_models
from app.infrastructure.db.models import product as db_models
from app.infrastructure.db.models import seller as seller_models
from app.infrastructure.db.models import branch as branch_models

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
            seller_id=p.seller_id
        )

    async def get_all(self) -> List[domain_models.Product]:
        result = await self.session.execute(
            select(db_models.Product).where(db_models.Product.is_available == True)
        )
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]

    async def get_by_id(self, product_id: uuid.UUID) -> Optional[domain_models.Product]:
        result = await self.session.execute(
            select(db_models.Product).where(db_models.Product.id == product_id)
        )
        db_product = result.scalar_one_or_none()
        if db_product:
            return self._to_domain(db_product)
        return None

    async def get_by_category(self, category: str) -> List[domain_models.Product]:
        result = await self.session.execute(
            select(db_models.Product).where(
                db_models.Product.category == category,
                db_models.Product.is_available == True
            )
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
            seller_id=product.seller_id
        )
        self.session.add(db_product)
        await self.session.flush()
        return self._to_domain(db_product)

    async def update(self, product: domain_models.Product) -> domain_models.Product:
        result = await self.session.execute(
            select(db_models.Product).where(db_models.Product.id == product.id)
        )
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

    async def search_semantic(self, embedding: List[float], limit: int = 5, threshold: Optional[float] = None) -> List[domain_models.Product]:
        # Using cosine distance (<=> operator in pgvector)
        stmt = select(db_models.Product).where(db_models.Product.is_available == True)
        
        if threshold is not None:
            stmt = stmt.where(db_models.Product.embedding.cosine_distance(embedding) < threshold)
            
        stmt = stmt.order_by(db_models.Product.embedding.cosine_distance(embedding)).limit(limit)
        
        result = await self.session.execute(stmt)
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]

    async def search_semantic_near(
        self, embedding: List[float], latitude: float, longitude: float,
        radius_m: int = 10000, limit: int = 5, threshold: Optional[float] = None
    ) -> List[domain_models.Product]:
        """Filter products to sellers with branches within radius_m, then rank by semantic similarity."""
        user_point = sa_func.ST_MakePoint(longitude, latitude)

        # Subquery: distinct product IDs whose seller has a branch within radius
        nearby_ids = (
            select(db_models.Product.id)
            .join(seller_models.Seller, db_models.Product.seller_id == seller_models.Seller.id)
            .join(branch_models.Branch, branch_models.Branch.seller_id == seller_models.Seller.id)
            .where(
                db_models.Product.is_available == True,
                sa_func.ST_DWithin(
                    branch_models.Branch.location,
                    sa_func.cast(user_point, Geography),
                    radius_m,
                ),
            )
            .distinct()
            .subquery()
        )

        # Outer query: filter to nearby products, order by cosine distance
        stmt = (
            select(db_models.Product)
            .where(db_models.Product.id.in_(select(nearby_ids.c.id)))
        )

        if threshold is not None:
            stmt = stmt.where(db_models.Product.embedding.cosine_distance(embedding) < threshold)

        stmt = stmt.order_by(db_models.Product.embedding.cosine_distance(embedding)).limit(limit)

        result = await self.session.execute(stmt)
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]
