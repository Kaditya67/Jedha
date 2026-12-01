from app.core.pagination import (
    CursorPage,
    CursorParams,
    Page,
    PaginationParams,
    paginate,
)


class TestPaginationParams:
    def test_defaults(self):
        params = PaginationParams()
        assert params.page == 1
        assert params.page_size == 20

    def test_offset_limit(self):
        params = PaginationParams(page=3, page_size=10)
        assert params.offset == 20
        assert params.limit == 10

    def test_offset_first_page(self):
        params = PaginationParams(page=1, page_size=15)
        assert params.offset == 0
        assert params.limit == 15


class TestCursorParams:
    def test_defaults(self):
        params = CursorParams()
        assert params.cursor is None
        assert params.limit == 20

    def test_with_cursor(self):
        params = CursorParams(cursor="abc123", limit=50)
        assert params.cursor == "abc123"
        assert params.limit == 50


class TestPage:
    def test_default_page(self):
        page = Page(items=["a", "b"], total=2, page=1, page_size=20, total_pages=1)
        assert page.items == ["a", "b"]
        assert page.total == 2
        assert page.page == 1
        assert page.page_size == 20
        assert page.total_pages == 1

    def test_total_pages_calculation(self):
        page = Page(items=[], total=50, page=1, page_size=20, total_pages=3)
        assert page.total_pages == 3

    def test_exact_total_pages(self):
        page = Page(items=[], total=40, page=1, page_size=20, total_pages=2)
        assert page.total_pages == 2

    def test_empty_total(self):
        page = Page(items=[], total=0, page=1, page_size=20, total_pages=1)
        assert page.total_pages == 1


class TestCursorPage:
    def test_no_more_items(self):
        page = CursorPage(items=["a", "b"], next_cursor=None, has_more=False)
        assert page.items == ["a", "b"]
        assert page.next_cursor is None
        assert page.has_more is False

    def test_has_more_items(self):
        page = CursorPage(items=["x"], next_cursor="abc", has_more=True)
        assert page.next_cursor == "abc"
        assert page.has_more is True


class TestPaginateFunction:
    def test_single_page(self):
        items = [{"id": i} for i in range(10)]
        result = paginate(
            items, total=10, params=PaginationParams(page=1, page_size=20)
        )
        assert len(result.items) == 10
        assert result.total == 10
        assert result.page == 1
        assert result.page_size == 20
        assert result.total_pages == 1

    def test_multiple_pages(self):
        items = list(range(100))
        result = paginate(
            items, total=100, params=PaginationParams(page=2, page_size=10)
        )
        assert result.items == list(range(10, 20))
        assert result.total_pages == 10

    def test_last_partial_page(self):
        items = list(range(25))
        result = paginate(
            items, total=25, params=PaginationParams(page=3, page_size=10)
        )
        assert result.items == list(range(20, 25))
        assert result.total_pages == 3

    def test_empty_items(self):
        result = paginate([], total=0, params=PaginationParams())
        assert result.items == []
        assert result.total == 0

    def test_page_out_of_range(self):
        items = list(range(5))
        result = paginate(
            items, total=5, params=PaginationParams(page=10, page_size=10)
        )
        assert result.items == []
        assert result.total_pages == 1
