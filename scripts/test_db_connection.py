"""Script to test database connectivity.

Usage:
    python -m scripts.test_db_connection
"""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings


async def test_connection():
    settings = get_settings()
    url = settings.DATABASE_URL
    print(f"Testing connection to: {url.split('@')[-1]}")  # Hide credentials

    try:
        engine = create_async_engine(url, echo=False)
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            print("✅ Connection Successful!")
            print(f"Result: {result.scalar()}")
        await engine.dispose()
    except Exception as e:
        print("❌ Connection Failed")
        print(f"Error: {e}")


if __name__ == "__main__":
    asyncio.run(test_connection())
