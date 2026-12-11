from uuid import UUID

from ninja import Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.pagination import paginated
from app.activities import services
from app.activities.schemas import ActivityTypeIn, ActivityTypeOut, ActivityTypePatch
from app.companies import services as companies


@api_controller("/companies", tags=["activity-types"], permissions=[IsAuthenticated])
class ActivityTypeController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/activity-types",
        response=PaginatedResponseSchema[ActivityTypeOut],
        url_name="activity-type-list",
    )
    @paginated()
    def list_activity_types(self, company_id: UUID, include_inactive: bool = False):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_activity_types(actor, include_inactive=include_inactive)

    @route.post(
        "/{company_id}/activity-types",
        response={201: ActivityTypeOut},
        url_name="activity-type-create",
    )
    def create_activity_type(self, company_id: UUID, payload: ActivityTypeIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_activity_type(actor=actor, **payload.dict()))

    @route.patch(
        "/{company_id}/activity-types/{type_id}",
        response=ActivityTypeOut,
        url_name="activity-type-update",
    )
    def update_activity_type(self, company_id: UUID, type_id: int, payload: ActivityTypePatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_activity_type(
            actor=actor, type_id=type_id, **payload.dict(exclude_unset=True)
        )
