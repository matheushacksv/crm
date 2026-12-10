"""Single place for list-endpoint pagination.

Usage on a controller route:

    @route.get("", response=PaginatedResponseSchema[ThingOut])
    @paginated()
    def list_things(self): return services.list_things(...)  # a QuerySet

Response: {"count", "next", "previous", "results"}; query params `page`, `page_size`.
"""

from ninja_extra.pagination import PageNumberPaginationExtra, paginate

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def paginated():
    return paginate(
        PageNumberPaginationExtra,
        page_size=DEFAULT_PAGE_SIZE,
        max_page_size=MAX_PAGE_SIZE,
    )
