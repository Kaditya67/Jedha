import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_app_settings
from app.core.database import get_db

router = APIRouter()
settings = get_app_settings()


@router.get("/")
async def health_check():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@router.get("/server/")
async def server_health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@router.get("/db/")
async def db_health(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
    except Exception:
        return {"status": "error", "timestamp": datetime.now(timezone.utc).isoformat()}


if settings.debug:

    @router.get("/celery/")
    async def celery_health():
        def _check():
            from celery import current_app

            current_app.connection().ensure_connection(max_retries=1)

        try:
            await asyncio.to_thread(_check)
            return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
        except Exception:
            return {
                "status": "error",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    @router.get("/rabbitmq/")
    async def rabbitmq_health():
        def _check():
            from app.pub_sub import PubSubClient

            with PubSubClient() as client:
                client.connect()

        try:
            await asyncio.to_thread(_check)
            return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
        except Exception:
            return {
                "status": "error",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    @router.get("/graphql/")
    async def graphql_health():
        return {
            "status": "unavailable",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
