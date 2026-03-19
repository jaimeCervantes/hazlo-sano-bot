import logging

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.PROJECT_NAME)
logging.basicConfig(level=logging.INFO)

app.include_router(router)


@app.get("/")
async def root():
    return {"message": f"{settings.PROJECT_NAME} is running"}
