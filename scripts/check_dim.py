from google import genai
from app.core.config import get_settings
import asyncio

async def check_dim():
    settings = get_settings()
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    model = 'models/gemini-embedding-001'
    print(f"Checking dimension for {model} with output_dimensionality=768...")
    try:
        response = client.models.embed_content(
            model=model,
            contents="test",
            config={'output_dimensionality': 768}
        )
        dim = len(response.embeddings[0].values)
        print(f"Dimension: {dim}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(check_dim())
