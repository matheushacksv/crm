from uuid import UUID

from django.db.models.functions import Lower
from ninja import Query, Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.listing import listing
from app.companies import services as companies
from app.tags import services
from app.tags.schemas import TagFilter, TagIn, TagOut, TagPatch


@api_controller("/companies", tags=["tags"], permissions=[IsAuthenticated])
class TagController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get("/{company_id}/tags", response=PaginatedResponseSchema[TagOut], url_name="tag-list")
    @listing(
        search_fields=["name"],
        ordering_fields={"name": Lower("name"), "created_at": "created_at"},
        default_ordering="name",
    )
    def list_tags(self, company_id: UUID, filters: Query[TagFilter]):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_tags(actor, filters=filters.get_filter_expression())

    @route.post("/{company_id}/tags", response={201: TagOut}, url_name="tag-create")
    def create_tag(self, company_id: UUID, payload: TagIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_tag(actor=actor, **payload.dict()))

    @route.get("/{company_id}/tags/{tag_id}", response=TagOut, url_name="tag-detail")
    def get_tag(self, company_id: UUID, tag_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_tag(actor, tag_id)

    @route.patch("/{company_id}/tags/{tag_id}", response=TagOut, url_name="tag-update")
    def update_tag(self, company_id: UUID, tag_id: int, payload: TagPatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_tag(actor=actor, tag_id=tag_id, **payload.dict(exclude_unset=True))

    @route.delete("/{company_id}/tags/{tag_id}", response={204: None}, url_name="tag-delete")
    def delete_tag(self, company_id: UUID, tag_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_tag(actor=actor, tag_id=tag_id)
        return Status(204, None)
