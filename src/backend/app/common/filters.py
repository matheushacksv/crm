"""Filter schemas: exact/range filters exposed as query params.

Entity filters subclass `TenantFilter` in `app/<app>/schemas.py`. Controllers turn
them into a `Q` (`filters.get_filter_expression()`) and pass it to the service, so
services stay free of HTTP/Ninja types:

    def list_things(actor: Membership, *, filters: Q | None = None) -> QuerySet[Thing]:
        return Thing.objects.for_tenant(actor).filter(filters or Q())

Free-text search and ordering are NOT filters: use `api.listing.listing(...)`.
"""

from datetime import datetime
from typing import Annotated

from ninja import FilterLookup, FilterSchema


class TenantFilter(FilterSchema):
    created_after: Annotated[datetime | None, FilterLookup("created_at__gte")] = None
    created_before: Annotated[datetime | None, FilterLookup("created_at__lt")] = None
