import logging
import uuid
from typing import Any

from app.domain.ports import repositories, services
from app.infrastructure.db.models import recommendation as recommendation_models

logger = logging.getLogger(__name__)

class ProductSearcher:
    def __init__(
        self,
        product_repo: repositories.ProductRepository,
        embedding_service: services.EmbeddingService,
        recommendation_repo: repositories.RecommendationRepository,
    ):
        self.product_repo = product_repo
        self.embedding_service = embedding_service
        self.recommendation_repo = recommendation_repo

    async def search_and_update_session(
        self,
        query: str,
        intent_name: str,
        user: Any,
        settings: Any,
        exclude_ids: list[uuid.UUID],
        current_session: recommendation_models.ProductRecommendation | None,
        is_more_request: bool,
    ) -> tuple[list[Any], recommendation_models.ProductRecommendation | None]:
        search_query = query if not is_more_request else (current_session.query if current_session else query)
        full_search_text = f"{search_query}. {intent_name}"
        
        logger.info("Performing rich semantic search: %s", full_search_text)
        rich_query_embedding = await self.embedding_service.generate_embedding(full_search_text)
        
        recommended_products = []
        if user.last_latitude is not None and user.last_longitude is not None:
            radius_m = settings.RECOMMENDATION_RADIUS_KM * 1000
            recommended_products = await self.product_repo.search_semantic_near(
                rich_query_embedding,
                latitude=user.last_latitude,
                longitude=user.last_longitude,
                radius_m=radius_m,
                pool_size=settings.RECOMMENDATION_POOL_SIZE,
                final_limit=settings.RECOMMENDATION_FINAL_LIMIT,
                threshold=settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD,
                exclude_ids=exclude_ids,
            )
        
        if not recommended_products:
            recommended_products = await self.product_repo.search_semantic(
                rich_query_embedding,
                pool_size=settings.RECOMMENDATION_POOL_SIZE,
                final_limit=settings.RECOMMENDATION_FINAL_LIMIT,
                threshold=settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD,
                exclude_ids=exclude_ids,
            )

        new_ids = [p.id for p in recommended_products]
        if recommended_products:
            if current_session:
                await self.recommendation_repo.add_product_ids(current_session.id, new_ids)
            else:
                current_session = await self.recommendation_repo.create(
                    user_id=user.id,
                    intent=intent_name,
                    query=query,
                    message_id=None,
                    product_ids=new_ids
                )
        return recommended_products, current_session
