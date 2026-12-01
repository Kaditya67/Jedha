from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class PaginationParams(BaseModel):
    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


class CursorParams(BaseModel):
    cursor: str | None = None
    limit: int = 20


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int

    model_config = ConfigDict(arbitrary_types_allowed=True)


class CursorPage(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None
    has_more: bool

    model_config = ConfigDict(arbitrary_types_allowed=True)


def paginate(items: list[T], total: int, params: PaginationParams) -> Page[T]:
    sliced = items[params.offset : params.offset + params.page_size]
    return Page(
        items=sliced,
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=max(1, (total + params.page_size - 1) // params.page_size),
    )


async def paginate_query(
    session_execute,
    query,
    params: PaginationParams,
    count_query=None,
) -> Page:
    if count_query is None:
        from sqlalchemy import func, select

        count_query = select(func.count()).select_from(query.subquery())

    total_result = await session_execute(count_query)
    total = total_result.scalar() or 0

    result = await session_execute(query.offset(params.offset).limit(params.limit))
    items = result.scalars().all()

    return Page(
        items=list(items),
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=max(1, (total + params.page_size - 1) // params.page_size),
    )


async def paginate_cursor(
    session_execute,
    query,
    params: CursorParams,
    cursor_column,
    encode_cursor,
    decode_cursor,
) -> CursorPage:
    if params.cursor:
        decoded = decode_cursor(params.cursor)
        query = query.where(cursor_column > decoded)

    result = await session_execute(query.limit(params.limit + 1))
    rows = result.scalars().all()

    has_more = len(rows) > params.limit
    items = rows[: params.limit]

    next_cursor = None
    if has_more and items:
        last = items[-1]
        next_cursor = encode_cursor(getattr(last, cursor_column.name))

    return CursorPage(items=list(items), next_cursor=next_cursor, has_more=has_more)
