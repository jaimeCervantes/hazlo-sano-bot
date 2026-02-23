import logging
from google import genai
from typing import List
from app.domain.ports.services import EmbeddingService

logger = logging.getLogger(__name__)

class GeminiEmbeddingService(EmbeddingService):
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.model_name = 'text-embedding-004'

    async def generate_embedding(self, text: str) -> List[float]:
        try:
            # text-embedding-004 output is 768 dimensions
            response = await self.client.aio.models.embed_content(
                model=self.model_name,
                contents=text
            )
            return response.embeddings[0].values
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            # Return zero vector if it fails as fallback (or handle otherwise)
            return [0.0] * 768
