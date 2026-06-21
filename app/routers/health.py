from fastapi import APIRouter

from app.config import settings
from app.database import check_database


router = APIRouter()


@router.get("/health")
def health():
    return {
        "ok": True,
        "database": check_database(),
        "version": settings.app.version,
    }
