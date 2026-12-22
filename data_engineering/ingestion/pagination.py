"""Pagination helpers for cursor- and page-based APIs (Phase 6)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any


def paginate_pages(
    fetch_page: Callable[[int], list[Any]],
    *,
    start_page: int = 1,
    max_pages: int = 20,
    limit: int | None = None,
) -> Iterator[Any]:
    """Iterate page-numbered API endpoints until empty page, max_pages, or limit."""
    yielded = 0
    for page in range(start_page, start_page + max_pages):
        items = fetch_page(page)
        if not items:
            break
        for item in items:
            yield item
            yielded += 1
            if limit is not None and yielded >= limit:
                return


def paginate_cursor(
    fetch_cursor: Callable[[str | None], tuple[list[Any], str | None]],
    *,
    max_requests: int = 50,
    limit: int | None = None,
) -> Iterator[Any]:
    """Iterate cursor-paginated APIs using only cursors returned by the source."""
    cursor: str | None = None
    yielded = 0
    for _ in range(max_requests):
        items, next_cursor = fetch_cursor(cursor)
        for item in items:
            yield item
            yielded += 1
            if limit is not None and yielded >= limit:
                return
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
