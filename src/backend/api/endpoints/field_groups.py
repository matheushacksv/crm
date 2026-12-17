from uuid import UUID

from django.db.models.functions import Lower
from ninja import Query, Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.listing import listing
from app.companies import services as companies
from app.customfields import services
from app.customfields.schemas import GroupFilter, GroupIn, GroupOrderIn, GroupOut, GroupPatch


@api_controller("/companies", tags=["custom-fields"], permissions=[IsAuthenticated])
class FieldGroupController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/custom-field-groups",
        response=PaginatedResponseSchema[GroupOut],
        url_name="custom-field-groups-list",
    )
    @listing(
        search_fields=["name"],
        ordering_fields={
            "position": "position",
            "name": Lower("name"),
            "created_at": "created_at",
        },
        default_ordering="position",
    )
    def list_groups(self, company_id: UUID, filters: Query[GroupFilter]):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_groups(actor, filters=filters.get_filter_expression())

    @route.post(
        "/{company_id}/custom-field-groups",
        response={201: GroupOut},
        url_name="custom-field-groups-create",
    )
    def create_group(self, company_id: UUID, payload: GroupIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_group(actor=actor, **payload.dict()))

    @route.put(
        "/{company_id}/custom-field-groups/order",
        response=list[GroupOut],
        url_name="custom-field-groups-reorder",
    )
    def reorder_groups(self, company_id: UUID, payload: GroupOrderIn):
        actor = companies.get_membership(self.current_user, company_id)
        return services.reorder_groups(
            actor=actor, entity=payload.entity, group_ids=payload.group_ids
        )

    @route.patch(
        "/{company_id}/custom-field-groups/{group_id}",
        response=GroupOut,
        url_name="custom-field-groups-update",
    )
    def update_group(self, company_id: UUID, group_id: int, payload: GroupPatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_group(actor=actor, group_id=group_id, name=payload.name)

    @route.delete(
        "/{company_id}/custom-field-groups/{group_id}",
        response={204: None},
        url_name="custom-field-groups-delete",
    )
    def delete_group(self, company_id: UUID, group_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_group(actor=actor, group_id=group_id)
        return Status(204, None)
