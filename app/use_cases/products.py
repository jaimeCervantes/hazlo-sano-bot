import uuid
import logging
from typing import List, Optional
from app.domain.ports import repositories, services
from app.domain.models.product import Product

logger = logging.getLogger(__name__)

class ProductUseCases:
    def __init__(
        self,
        product_repo: repositories.ProductRepository,
        embedding_service: services.EmbeddingService
    ):
        self.product_repo = product_repo
        self.embedding_service = embedding_service

    def _build_embedding_text(self, product: Product) -> str:
        """Constructs a comprehensive string representation of the product for embedding generation."""
        parts = [
            f"Nombre: {product.name}",
            f"Categoría: {product.category}",
        ]
        if product.sub_category:
            parts.append(f"Sub-categoría: {product.sub_category}")
        if product.description:
            parts.append(f"Descripción: {product.description}")
        if product.tags:
            parts.append(f"Etiquetas: {', '.join(product.tags)}")
        if product.price is not None:
            parts.append(f"Precio: ${product.price:.2f}")
        
        return "\n".join(parts)

    async def create_product(self, product: Product) -> Product:
        """Creates a product and auto-generates its semantic embedding."""
        embedding_text = self._build_embedding_text(product)
        logger.info(f"Generating embedding for new product: {product.name}")
        product.embedding = await self.embedding_service.generate_embedding(embedding_text)
        return await self.product_repo.create(product)

    async def update_product(self, product: Product) -> Product:
        """Updates a product and re-generates its semantic embedding."""
        # Check if the product exists first
        existing_product = await self.product_repo.get_by_id(product.id)
        if not existing_product:
            raise ValueError(f"Product with id {product.id} not found")

        embedding_text = self._build_embedding_text(product)
        logger.info(f"Re-generating embedding for product: {product.name}")
        product.embedding = await self.embedding_service.generate_embedding(embedding_text)
        return await self.product_repo.update(product)

    async def get_all_products(self) -> List[Product]:
        return await self.product_repo.get_all()

    async def get_product(self, product_id: uuid.UUID) -> Optional[Product]:
        return await self.product_repo.get_by_id(product_id)
