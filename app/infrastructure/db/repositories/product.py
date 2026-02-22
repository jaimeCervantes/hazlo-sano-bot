from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.domain.ports import repositories
from app.domain.models import product as domain_models
from app.infrastructure.db.models import product as db_models

class PostgresProductRepository(repositories.ProductRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self) -> List[domain_models.Product]:
        result = await self.session.execute(select(db_models.Product).where(db_models.Product.is_available == True))
        db_products = result.scalars().all()
        return [
            domain_models.Product(
                id=p.id,
                name=p.name,
                price=p.price,
                is_available=p.is_available,
                description=p.description
            ) for p in db_products
        ]

    async def get_by_id(self, product_id: str) -> Optional[domain_models.Product]:
        result = await self.session.execute(select(db_models.Product).where(db_models.Product.id == product_id))
        db_product = result.scalar_one_or_none()
        if db_product:
            return domain_models.Product(
                id=db_product.id,
                name=db_product.name,
                price=db_product.price,
                is_available=db_product.is_available,
                description=db_product.description
            )
        return None
