import logging

from google import genai

from app.domain.ports.services import EmbeddingService, EmbeddingUnavailableError

logger = logging.getLogger(__name__)


class GeminiEmbeddingService(EmbeddingService):
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.model_name = "models/gemini-embedding-001"

    async def generate_embedding(self, text: str) -> list[float]:
        try:
            # We use models/gemini-embedding-001 with 768 dimensions
            # output_dimensionality is supported via Matryoshka Representation Learning
            response = await self.client.aio.models.embed_content(
                model=self.model_name, contents=text, config={"output_dimensionality": 768}
            )
            return response.embeddings[0].values
        except Exception as e:
            # Antes se devolvía un vector de ceros. No se parece a nada, así que la búsqueda volvía
            # vacía sin avisar (2026-11-13: cuota agotada y «no encontré» con seis panes en catálogo).
            logger.error("Failed to generate embedding: %s", e)
            raise EmbeddingUnavailableError(str(e)) from e
