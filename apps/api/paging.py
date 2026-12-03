"""Pages of results for the API lists (S17 A2): 100 by default, up to 1,000."""

from __future__ import annotations

from .auth import ApiError

PAGE_SIZE = 100
MAX_PAGE_SIZE = 1000


def _whole(value: str) -> int | None:
    value = value.strip()
    return int(value) if value.isdigit() else None


def page_of(request, queryset, serialize) -> dict:
    """count, page, pages, page_size, next, previous and results for `queryset`.

    `serialize(objects)` turns one page of objects into a list of dicts, so a page can be
    worked out in bulk. next and previous are relative URLs that keep the other parameters.
    """
    params = request.GET
    size = PAGE_SIZE
    if "page_size" in params:
        size = _whole(params["page_size"]) or 0
        if not 1 <= size <= MAX_PAGE_SIZE:
            raise ApiError(400, f"page_size must be a whole number from 1 to {MAX_PAGE_SIZE}.")
    page = 1
    if "page" in params:
        page = _whole(params["page"]) or 0
        if page < 1:
            raise ApiError(400, "page must be a whole number.")
    count = queryset.count()
    pages = max(1, -(-count // size))
    if page > pages:
        raise ApiError(
            404,
            f"Page {page} does not exist; there {'is' if pages == 1 else 'are'} "
            f"{pages} page{'s' if pages != 1 else ''}.",
        )
    start = (page - 1) * size
    objects = list(queryset[start : start + size])
    return {
        "count": count,
        "page": page,
        "pages": pages,
        "page_size": size,
        "next": _page_url(request, page + 1) if page < pages else None,
        "previous": _page_url(request, page - 1) if page > 1 else None,
        "results": serialize(objects),
    }


def _page_url(request, page: int) -> str:
    query = request.GET.copy()
    query["page"] = str(page)
    return f"{request.path}?{query.urlencode()}"
