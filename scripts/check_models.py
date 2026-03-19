import asyncio

from google import genai

from app.core.config import get_settings


async def list_models():
    settings = get_settings()
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    print("Listing available models...")
    try:
        # Use the synchronous list_models or similar if available,
        # but let's just try to catch the error or find the right method.
        # In google-genai, it's client.models.list()
        for m in client.models.list():
            if "embed" in m.name.lower():
                print(f"Name: {m.name}, Supported Actions: {m.supported_actions}")
    except Exception as e:
        print(f"Error: {e}")


if __name__ == "__main__":
    asyncio.run(list_models())
