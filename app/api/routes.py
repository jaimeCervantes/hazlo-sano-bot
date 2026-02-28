from fastapi import APIRouter

from app.api.endpoints import whatsapp
from app.core.config import get_settings

settings = get_settings()

router = APIRouter(prefix=settings.API_V1_STR)


@router.get("/health")
async def health_check():
    return {"status": "ok"}


router.include_router(whatsapp.router, tags=["whatsapp"], prefix="/whatsapp")
