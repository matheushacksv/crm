from uuid import UUID

from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated

from api.endpoints.base import BaseController
from app.companies import services as companies
from app.deals import services
from app.deals.schemas import LostReasonOut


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
