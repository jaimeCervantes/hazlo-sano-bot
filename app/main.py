import logging

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(title=settings.PROJECT_NAME)
logging.basicConfig(level=logging.INFO)
# `httpx` anota cada petición en INFO con su URL completa, y las de Telegram llevan el token del bot
# en la ruta. Sus fallas siguen saliendo: las registra quien hace la petición.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

app.include_router(router)


@app.get("/")
async def root():
    return {"message": f"{settings.PROJECT_NAME} is running"}
