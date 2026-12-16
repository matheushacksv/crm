from uuid import UUID

from django.db.models.functions import Lower
from ninja import Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.listing import listing
from app.companies import services as companies
from app.filters import services
from app.filters.models import FilterScope
from app.filters.schemas import (
    FavoritesIn,
    FavoritesOut,
    SavedFilterIn,
    SavedFilterOut,
    SavedFilterPatch,
)


@api_controller("/companies", tags=["filters"], permissions=[IsAuthenticated])
class FilterController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/filters",
        response=PaginatedResponseSchema[SavedFilterOut],
        url_name="filter-list",
    )
    @listing(
        search_fields=["name"],
        ordering_fields={"name": Lower("name"), "created_at": "created_at"},
        default_ordering="name",
    )
    def list_filters(self, company_id: UUID, scope: FilterScope | None = None):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_filters(actor, scope=scope)

    @route.post("/{company_id}/filters", response={201: SavedFilterOut}, url_name="filter-create")
    def create_filter(self, company_id: UUID, payload: SavedFilterIn):
        actor = companies.get_membership(self.current_user, company_id)
        data = {**payload.dict(), "conditions": payload.conditions.model_dump()}
        return Status(201, services.create_filter(actor=actor, **data))

    # Declared before `/{filter_id}`; `filter_id: int` wouldn't match "favorites" anyway.
    @route.get(
        "/{company_id}/filters/favorites", response=FavoritesOut, url_name="filter-favorites"
    )
    def get_favorites(self, company_id: UUID):
        actor = companies.get_membership(self.current_user, company_id)
        return {"keys": services.list_favorites(actor)}

    @route.put(
        "/{company_id}/filters/favorites", response=FavoritesOut, url_name="filter-favorites-set"
    )
    def set_favorites(self, company_id: UUID, payload: FavoritesIn):
        actor = companies.get_membership(self.current_user, company_id)
        return {"keys": services.set_favorites(actor=actor, keys=payload.keys)}

    @route.get(
        "/{company_id}/filters/{filter_id}", response=SavedFilterOut, url_name="filter-detail"
    )
    def get_filter(self, company_id: UUID, filter_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_filter(actor, filter_id)

    @route.patch(
        "/{company_id}/filters/{filter_id}", response=SavedFilterOut, url_name="filter-update"
    )
    def update_filter(self, company_id: UUID, filter_id: int, payload: SavedFilterPatch):
        actor = companies.get_membership(self.current_user, company_id)
        data = payload.dict(exclude_unset=True)
        if "conditions" in data:
            data["conditions"] = payload.conditions.model_dump()  # type: ignore[union-attr]  # null is rejected
        return services.update_filter(actor=actor, filter_id=filter_id, **data)

    @route.delete(
        "/{company_id}/filters/{filter_id}", response={204: None}, url_name="filter-delete"
    )
    def delete_filter(self, company_id: UUID, filter_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_filter(actor=actor, filter_id=filter_id)
        return Status(204, None)
