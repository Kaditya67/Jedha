from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.database import Base
from app.core.settings.app import AppSettings
from app.users.authentication import close_httpx_client


async def connect_to_db(app: FastAPI, settings: AppSettings) -> None:
    logger.info("Connecting to PostgreSQL")

    engine: AsyncEngine = create_async_engine(
        str(settings.database_url),
        pool_size=settings.max_connection_count,
        max_overflow=10,
        pool_pre_ping=True,
        pool_timeout=30,
        echo=settings.debug,
    )

    if settings.debug:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    app.state.db_engine = engine
    logger.info("Connection established")


async def close_db_connection(app: FastAPI) -> None:
    logger.info("Closing connection to database")

    engine = getattr(app.state, "db_engine", None)
    if engine is not None:
        await engine.dispose()

    logger.info("Connection closed")


def create_lifespan(
    settings: AppSettings,
) -> Callable[[FastAPI], AsyncGenerator[None, None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        await connect_to_db(app, settings)
        try:
            yield
        finally:
            await close_httpx_client()
            await close_db_connection(app)

    return lifespan
