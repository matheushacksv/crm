from uuid import UUID

from ninja import Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated

from api.endpoints.base import BaseController
from app.companies import services as companies
from app.deals import services
from app.deals.schemas import LostReasonIn, LostReasonOrderIn, LostReasonOut, LostReasonPatch


@api_controller("/companies", tags=["lost-reasons"], permissions=[IsAuthenticated])
class LostReasonController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/lost-reasons",
        response=list[LostReasonOut],
        url_name="lost-reason-list",
    )
    def list_lost_reasons(self, company_id: UUID):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_lost_reasons(actor)

    @route.post(
        "/{company_id}/lost-reasons",
        response={201: LostReasonOut},
        url_name="lost-reason-create",
    )
    def create_lost_reason(self, company_id: UUID, payload: LostReasonIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_lost_reason(actor=actor, name=payload.name))

    @route.put(
        "/{company_id}/lost-reasons/order",
        response=list[LostReasonOut],
        url_name="lost-reason-reorder",
    )
    def reorder_lost_reasons(self, company_id: UUID, payload: LostReasonOrderIn):
        actor = companies.get_membership(self.current_user, company_id)
        return services.reorder_lost_reasons(actor=actor, reason_ids=payload.reason_ids)

    @route.patch(
        "/{company_id}/lost-reasons/{reason_id}",
        response=LostReasonOut,
        url_name="lost-reason-update",
    )
    def update_lost_reason(self, company_id: UUID, reason_id: int, payload: LostReasonPatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_lost_reason(actor=actor, reason_id=reason_id, name=payload.name)

    @route.delete(
        "/{company_id}/lost-reasons/{reason_id}",
        response={204: None},
        url_name="lost-reason-delete",
    )
    def delete_lost_reason(self, company_id: UUID, reason_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_lost_reason(actor=actor, reason_id=reason_id)
        return Status(204, None)
