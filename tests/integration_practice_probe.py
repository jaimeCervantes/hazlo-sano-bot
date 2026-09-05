"""Comprobación manual del extremo a extremo: pregunta real → práctica real, contra la base.

No es una prueba de pytest a propósito: necesita la base compartida sembrada y una clave de Gemini,
y las suites de este repo no dependen de credenciales externas. Se corre a mano cuando se toca el
catálogo o la función `recommend_practices`.

    .venv/Scripts/python.exe -m tests.integration_practice_probe
"""

import asyncio
import os

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.infrastructure.db.repositories.practice import PostgresPracticeRepository
from app.use_cases.messages.practices import PracticeAdvisor, format_practice

PREGUNTAS = [
    ("no puedo dormir, me despierto a media noche", "Sleep and rest"),
    ("me la paso sentado todo el día frente a la computadora", "Conscious movement and exercise"),
    ("me siento muy solo últimamente", "Emotional and psychological health"),
    ("llego tarde y termino cenando cualquier cosa", "Natural and nutritious food"),
    ("¿a qué hora abren?", "Find product or service"),
]


class _GeminiEmbeddings:
    """El mismo modelo que el catálogo: otro produciría vecinos absurdos sin fallar."""

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def generate_embedding(self, text: str) -> list[float]:
        import httpx

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-embedding-001:embedContent"
        )
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json={
                    "model": "models/gemini-embedding-001",
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": 768,
                },
            )
            response.raise_for_status()
            return response.json()["embedding"]["values"]


async def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("Falta GEMINI_API_KEY")

    engine = create_async_engine(get_settings().DATABASE_URL)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with session_factory() as session:
        advisor = PracticeAdvisor(
            practice_repo=PostgresPracticeRepository(session),
            embedding_service=_GeminiEmbeddings(api_key),
        )
        for query, intent in PREGUNTAS:
            practice = await advisor.advise(query=query, intent_name=intent)
            print(f"\n=== «{query}»  [{intent}] ===")
            if practice is None:
                print("(sin práctica: la intención no es de pilar o nada quedó bajo el umbral)")
            else:
                print(format_practice(practice))

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
