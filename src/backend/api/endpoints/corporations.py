from uuid import UUID

from django.db.models.functions import Lower
from ninja import Query, Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.listing import listing
from app.companies import services as companies
from app.corporations import services
from app.corporations.schemas import (
    CorporationFilter,
    CorporationIn,
    CorporationOut,
    CorporationPatch,
)


@api_controller("/companies", tags=["corporations"], permissions=[IsAuthenticated])
class CorporationController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/corporations",
        response=PaginatedResponseSchema[CorporationOut],
        url_name="corporation-list",
    )
    @listing(
        search_fields=["name", "cnpj", "phones__number", "emails__email", "city"],
        ordering_fields={
            "name": Lower("name"),
            "city": Lower("city"),
            "created_at": "created_at",
            "updated_at": "updated_at",
            "people_count": "people_count",
        },
        default_ordering="name",
    )
    def list_corporations(self, company_id: UUID, filters: Query[CorporationFilter]):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_corporations(actor, filters=filters.get_filter_expression())

    @route.post(
        "/{company_id}/corporations", response={201: CorporationOut}, url_name="corporation-create"
    )
    def create_corporation(self, company_id: UUID, payload: CorporationIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_corporation(actor=actor, **payload.dict()))

    @route.get(
        "/{company_id}/corporations/{corporation_id}",
        response=CorporationOut,
        url_name="corporation-detail",
    )
    def get_corporation(self, company_id: UUID, corporation_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_corporation(actor, corporation_id)

    @route.patch(
        "/{company_id}/corporations/{corporation_id}",
        response=CorporationOut,
        url_name="corporation-update",
    )
    def update_corporation(self, company_id: UUID, corporation_id: int, payload: CorporationPatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_corporation(
            actor=actor, corporation_id=corporation_id, **payload.dict(exclude_unset=True)
        )

    @route.delete(
        "/{company_id}/corporations/{corporation_id}",
        response={204: None},
        url_name="corporation-delete",
    )
    def delete_corporation(self, company_id: UUID, corporation_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_corporation(actor=actor, corporation_id=corporation_id)
        return Status(204, None)
