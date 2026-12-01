from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks

from app.ai.views import router as ai_router
from app.health.views import router as health_router
from app.lothal.views import router as lothal_router
from app.sales.views import router as sales_router

router = APIRouter()
router.include_router(health_router, prefix="/health", tags=["health"])
router.include_router(lothal_router, prefix="/v1/lothal", tags=["lothal"])
router.include_router(ai_router, prefix="/v1/ai", tags=["ai"])
router.include_router(sales_router, prefix="/v1/sales", tags=["sales"])


def _log_background(message: str) -> None:
    import logging

    logging.getLogger(__name__).info("Background task: %s", message)


@router.post("/notify", tags=["example"])
async def notify(message: str, background_tasks: BackgroundTasks):
    background_tasks.add_task(_log_background, message)
    return {
        "status": "accepted",
        "message": message,
        "queued_at": datetime.now(timezone.utc).isoformat(),
    }
