from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings

settings = get_settings()

# Create Async Engine
engine = create_async_engine(settings.DATABASE_URL, echo=True)

# Create Session Factory
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


# Dependency
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
