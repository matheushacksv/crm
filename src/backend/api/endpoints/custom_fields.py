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
from app.customfields.models import StandardDealFieldKey
from app.customfields.schemas import (
    FieldFilter,
    FieldIn,
    FieldOrderIn,
    FieldOut,
    FieldPatch,
    StandardFieldOut,
    StandardFieldPatch,
)


@api_controller("/companies", tags=["custom-fields"], permissions=[IsAuthenticated])
class CustomFieldController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/custom-fields",
        response=PaginatedResponseSchema[FieldOut],
        url_name="custom-field-list",
    )
    @listing(
        search_fields=["name", "key"],
        ordering_fields={
            "position": "position",
            "name": Lower("name"),
            "created_at": "created_at",
        },
        default_ordering="position",
    )
    def list_fields(self, company_id: UUID, filters: Query[FieldFilter]):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_fields(actor, filters=filters.get_filter_expression())

    @route.post(
        "/{company_id}/custom-fields", response={201: FieldOut}, url_name="custom-field-create"
    )
    def create_field(self, company_id: UUID, payload: FieldIn):
        actor = companies.get_membership(self.current_user, company_id)
        field = services.create_field(actor=actor, **payload.dict())
        return Status(201, services.get_field(actor, field.pk))

    # Declared before `custom-fields/{field_id}` so "order" can never be read as an id.
    @route.put(
        "/{company_id}/custom-fields/order",
        response=list[FieldOut],
        url_name="custom-field-reorder",
    )
    def reorder_fields(self, company_id: UUID, payload: FieldOrderIn):
        actor = companies.get_membership(self.current_user, company_id)
        return services.reorder_fields(
            actor=actor, entity=payload.entity, field_ids=payload.field_ids
        )

    @route.get(
        "/{company_id}/custom-fields/standard",
        response=list[StandardFieldOut],
        url_name="custom-fields-standard-list",
    )
    def list_standard_fields(self, company_id: UUID):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_standard_fields(actor)

    @route.patch(
        "/{company_id}/custom-fields/standard/{key}",
        response=StandardFieldOut,
        url_name="custom-fields-standard-update",
    )
    def update_standard_field(
        self, company_id: UUID, key: StandardDealFieldKey, payload: StandardFieldPatch
    ):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_standard_field(
            actor=actor, key=key, **payload.dict(exclude_unset=True)
        )

    @route.get(
        "/{company_id}/custom-fields/{field_id}",
        response=FieldOut,
        url_name="custom-field-detail",
    )
    def get_field(self, company_id: UUID, field_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_field(actor, field_id)

    @route.patch(
        "/{company_id}/custom-fields/{field_id}",
        response=FieldOut,
        url_name="custom-field-update",
    )
    def update_field(self, company_id: UUID, field_id: int, payload: FieldPatch):
        actor = companies.get_membership(self.current_user, company_id)
        services.update_field(actor=actor, field_id=field_id, **payload.dict(exclude_unset=True))
        return services.get_field(actor, field_id)

    @route.delete(
        "/{company_id}/custom-fields/{field_id}",
        response={204: None},
        url_name="custom-field-delete",
    )
    def delete_field(self, company_id: UUID, field_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_field(actor=actor, field_id=field_id)
        return Status(204, None)
