import logging
import traceback

from google import genai

from app.domain.ports.services import EmbeddingService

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
            logger.error(f"Failed to generate embedding: {e}")
            traceback.print_exc()
            # Return zero vector if it fails as fallback (or handle otherwise)
            return [0.0] * 768
