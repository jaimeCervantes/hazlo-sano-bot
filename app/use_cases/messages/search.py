import logging
import uuid
from typing import Any

from app.domain.ports import repositories, services
from app.infrastructure.db.models import recommendation as recommendation_models

from .keywords import search_keywords

logger = logging.getLogger(__name__)

# Candidatos por palabra en la búsqueda literal de respaldo.
_KEYWORD_POOL_SIZE = 20

# Más largo que esto ya no son términos: es prosa.
#
# Y la prosa mide peor. El embedding de un texto largo es un promedio, y ese promedio se desliza
# hacia el centro de masa del catálogo —que aquí es alimentación—, alejándose de todos los productos
# a la vez. Medido con la conversación del 2026-09-16: buscar con el consejo entero (806 caracteres)
# sobre sueño devolvía *Suero natural* y *Pan de Masa Madre*, y expulsaba al Triptófano y a las sales
# de lavanda. Cuatro sustantivos devuelven las sales a 0.333.
MAX_TERMS_LENGTH = 200


def search_terms(entities: dict[str, Any] | None) -> str | None:
    """Los sustantivos concretos que el modelo propuso buscar, o None si no dio ninguno.

    Devolver None es una respuesta legítima: significa «busca con lo que escribió la persona», que
    es lo que este bot hizo siempre. El campo llega de un JSON generado, así que puede venir como
    lista, como cadena, vacío o como cualquier otra cosa; nada de eso puede tumbar una búsqueda.
    """
    if not entities:
        return None

    raw = entities.get("search_terms")
    if isinstance(raw, list):
        raw = ", ".join(str(item) for item in raw)
    if not isinstance(raw, str):
        return None

    terms = " ".join(raw.split()).strip(" .,;")
    if not terms:
        return None
    return terms[:MAX_TERMS_LENGTH]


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

    async def open_offer(self, user: Any, intent_name: str, query: str) -> recommendation_models.ProductRecommendation:
        """Abre la sesión sin buscar todavía: queda ofrecida y esperando respuesta.

        Se guarda ahora y no al aceptar porque la consulta que hay que buscar es **esta**, la que la
        persona acaba de escribir. Un «sí» tres mensajes después no la lleva consigo.

        Nace con `accepted_at` nulo, que es lo que distingue una oferta sin contestar de una
        búsqueda ya entregada — y lo que permite saber, por primera vez, a cuánta gente le interesa
        el catálogo cuando se le pregunta en vez de dárselo.
        """
        return await self.recommendation_repo.create(
            user_id=user.id, intent=intent_name, query=query, message_id=None, product_ids=[], accepted=False
        )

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
        try:
            rich_query_embedding = await self.embedding_service.generate_embedding(full_search_text)
        except services.EmbeddingUnavailableError as error:
            logger.warning("Embeddings unavailable (%s); falling back to keyword search", error)
            recommended_products = await self._search_by_keywords(
                search_query, limit=settings.RECOMMENDATION_FINAL_LIMIT, exclude_ids=exclude_ids
            )
            return await self._record(recommended_products, query, intent_name, user, current_session)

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

        if len(recommended_products) == 0:
            recommended_products = await self.product_repo.search_semantic(
                rich_query_embedding,
                pool_size=settings.RECOMMENDATION_POOL_SIZE,
                final_limit=settings.RECOMMENDATION_FINAL_LIMIT,
                threshold=settings.RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD,
                exclude_ids=exclude_ids,
            )

        return await self._record(recommended_products, query, intent_name, user, current_session)

    async def _search_by_keywords(self, text: str, limit: int, exclude_ids: list[uuid.UUID]) -> list[Any]:
        """Las publicaciones que contienen más palabras del mensaje, de más a menos.

        Una consulta literal por palabra (el repositorio ya sabe buscar texto) y se cuenta en cuántas
        aparece cada publicación: «pan de masa madre» deja arriba lo que tiene las tres palabras.
        Una palabra en el título vale el doble que en la descripción: con el catálogo real, una miel
        cuya descripción decía «pan» y «madre» empataba con los panes de masa madre.
        """
        excluded = set(exclude_ids)
        hits: dict[Any, int] = {}
        products: dict[Any, Any] = {}
        for word in search_keywords(text):
            for product in await self.product_repo.search_by_text(word, limit=_KEYWORD_POOL_SIZE):
                if product.id in excluded:
                    continue
                products[product.id] = product
                in_title = word in (product.name or "").lower()
                hits[product.id] = hits.get(product.id, 0) + (2 if in_title else 1)

        ranked = sorted(hits, key=lambda product_id: hits[product_id], reverse=True)
        return [products[product_id] for product_id in ranked[:limit]]

    async def _record(
        self,
        recommended_products: list[Any],
        query: str,
        intent_name: str,
        user: Any,
        current_session: recommendation_models.ProductRecommendation | None,
    ) -> tuple[list[Any], recommendation_models.ProductRecommendation | None]:
        new_ids = [p.id for p in recommended_products]

        if current_session:
            await self.recommendation_repo.add_product_ids(current_session.id, new_ids)
            # Buscar sobre una oferta sin contestar solo ocurre cuando alguien contestó que sí.
            if getattr(current_session, "accepted_at", None) is None:
                await self.recommendation_repo.mark_accepted(current_session.id)
        else:
            current_session = await self.recommendation_repo.create(
                user_id=user.id, intent=intent_name, query=query, message_id=None, product_ids=new_ids
            )
        return recommended_products, current_session
