from fastapi import APIRouter

from app.api.endpoints import facebook, telegram, whatsapp
from app.core.config import get_settings

settings = get_settings()

router = APIRouter(prefix=settings.API_V1_STR)


@router.get("/health")
async def health_check():
    return {"status": "ok"}


router.include_router(whatsapp.router, tags=["whatsapp"], prefix="/whatsapp")
router.include_router(facebook.router, tags=["facebook"], prefix="/facebook")
router.include_router(telegram.router, tags=["telegram"], prefix="/telegram")
