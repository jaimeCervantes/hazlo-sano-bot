from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.domain.ports import repositories
from app.domain.models import product as domain_models
from app.infrastructure.db.models import product as db_models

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
            embedding=p.embedding
        )

    async def get_all(self) -> List[domain_models.Product]:
        result = await self.session.execute(
            select(db_models.Product).where(db_models.Product.is_available == True)
        )
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]

    async def get_by_id(self, product_id: str) -> Optional[domain_models.Product]:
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

    async def search_semantic(self, embedding: List[float], limit: int = 5, threshold: Optional[float] = None) -> List[domain_models.Product]:
        # Using cosine distance (<=> operator in pgvector)
        stmt = select(db_models.Product).where(db_models.Product.is_available == True)
        
        if threshold is not None:
            stmt = stmt.where(db_models.Product.embedding.cosine_distance(embedding) < threshold)
            
        stmt = stmt.order_by(db_models.Product.embedding.cosine_distance(embedding)).limit(limit)
        
        result = await self.session.execute(stmt)
        db_products = result.scalars().all()
        return [self._to_domain(p) for p in db_products]
