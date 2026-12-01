from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from sqlalchemy import Column, DateTime, Index, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import declarative_base, joinedload, selectinload, subqueryload

Base = declarative_base()

M = TypeVar("M", bound=Base)


class TimestampMixin:
    created_at: DateTime = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: DateTime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class BaseRepository(Generic[M]):
    def __init__(self, session: AsyncSession, model: type[M]):
        self.session = session
        self.model = model

    async def get(self, id: Any, load: list[Any] | None = None) -> M | None:
        stmt = select(self.model).where(self.model.id == id)
        if load:
            stmt = stmt.options(*load)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_multi(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        load: list[Any] | None = None,
        order_by: Any | None = None,
        filters: list[Any] | None = None,
    ) -> Sequence[M]:
        stmt = select(self.model)
        if filters:
            stmt = stmt.where(*filters)
        if load:
            stmt = stmt.options(*load)
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        stmt = stmt.offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def create(self, **kwargs: Any) -> M:
        instance = self.model(**kwargs)
        self.session.add(instance)
        await self.session.commit()
        await self.session.refresh(instance)
        return instance

    async def update(self, instance: M, **kwargs: Any) -> M:
        for key, value in kwargs.items():
            setattr(instance, key, value)
        await self.session.commit()
        await self.session.refresh(instance)
        return instance

    async def delete(self, instance: M) -> None:
        await self.session.delete(instance)
        await self.session.commit()


def default_indexes(table_name: str) -> list[Index]:
    return [
        Index(f"ix_{table_name}_created_at", "created_at"),
        Index(f"ix_{table_name}_updated_at", "updated_at"),
    ]


__all__ = [
    "Base",
    "BaseRepository",
    "TimestampMixin",
    "default_indexes",
    "joinedload",
    "selectinload",
    "subqueryload",
]
