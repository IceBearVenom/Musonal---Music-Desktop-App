from fastapi import APIRouter

from app.routes.media import router as media_router
from app.routes.queue import router as queue_router

api_router = APIRouter()
api_router.include_router(media_router)
api_router.include_router(queue_router)

__all__ = ["api_router", "media_router", "queue_router"]
