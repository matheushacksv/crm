from uuid import UUID

from django.db.models.functions import Lower
from ninja import Query, Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.listing import apply_search, listing
from app.companies import services as companies
from app.people import services
from app.people.schemas import (
    PersonBulkDeleteIn,
    PersonBulkOut,
    PersonBulkUpdateIn,
    PersonFilter,
    PersonIn,
    PersonOut,
    PersonPatch,
    PersonSelection,
)

PERSON_SEARCH_FIELDS = ["name", "cpf", "phones__number", "emails__email"]


def _selected(actor, selection: PersonSelection):
    people = services.select_people(actor, ids=selection.ids, exclude_ids=selection.exclude_ids)
    return apply_search(people, PERSON_SEARCH_FIELDS, selection.search)


@api_controller("/companies", tags=["people"], permissions=[IsAuthenticated])
class PersonController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/people", response=PaginatedResponseSchema[PersonOut], url_name="person-list"
    )
    @listing(
        search_fields=PERSON_SEARCH_FIELDS,
        ordering_fields={
            "name": Lower("name"),
            "created_at": "created_at",
            "updated_at": "updated_at",
        },
        default_ordering="name",
    )
    def list_people(self, company_id: UUID, filters: Query[PersonFilter]):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_people(actor, filters=filters.get_filter_expression())

    @route.post(
        "/{company_id}/people/bulk-update", response=PersonBulkOut, url_name="person-bulk-update"
    )
    def bulk_update_people(self, company_id: UUID, payload: PersonBulkUpdateIn):
        actor = companies.get_membership(self.current_user, company_id)
        changes = payload.changes.dict(exclude_unset=True)
        people = _selected(actor, payload.selection)
        return {"count": services.bulk_update_people(actor=actor, people=people, changes=changes)}

    @route.post(
        "/{company_id}/people/bulk-delete", response=PersonBulkOut, url_name="person-bulk-delete"
    )
    def bulk_delete_people(self, company_id: UUID, payload: PersonBulkDeleteIn):
        actor = companies.get_membership(self.current_user, company_id)
        people = _selected(actor, payload.selection)
        return {"count": services.bulk_delete_people(actor=actor, people=people)}

    @route.post("/{company_id}/people", response={201: PersonOut}, url_name="person-create")
    def create_person(self, company_id: UUID, payload: PersonIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_person(actor=actor, **payload.dict()))

    @route.get("/{company_id}/people/{person_id}", response=PersonOut, url_name="person-detail")
    def get_person(self, company_id: UUID, person_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_person(actor, person_id)

    @route.patch("/{company_id}/people/{person_id}", response=PersonOut, url_name="person-update")
    def update_person(self, company_id: UUID, person_id: int, payload: PersonPatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_person(
            actor=actor, person_id=person_id, **payload.dict(exclude_unset=True)
        )

    @route.delete(
        "/{company_id}/people/{person_id}", response={204: None}, url_name="person-delete"
    )
    def delete_person(self, company_id: UUID, person_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_person(actor=actor, person_id=person_id)
        return Status(204, None)
