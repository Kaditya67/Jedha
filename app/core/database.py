from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def get_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    engine = getattr(request.app.state, "db_engine", None)
    if engine is None:
        raise RuntimeError(
            "Database engine is not initialized. Check lifespan startup."
        )

    sessionmaker = get_sessionmaker(engine)
    async with sessionmaker() as session:
        yield session


async def get_db_optional(
    request: Request,
) -> AsyncGenerator[AsyncSession | None, None]:
    engine = getattr(request.app.state, "db_engine", None)
    if engine is None:
        yield None
        return

    sessionmaker = get_sessionmaker(engine)
    async with sessionmaker() as session:
        yield session
