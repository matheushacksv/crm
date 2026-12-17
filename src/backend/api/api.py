from django.http import HttpRequest, HttpResponse
from ninja_extra import NinjaExtraAPI
from ninja_jwt.authentication import JWTAuth

from api.endpoints.activities import ActivityController
from api.endpoints.activity_types import ActivityTypeController
from api.endpoints.auth import ThrottledJWTController, TokenBlacklistController
from api.endpoints.companies import CompanyController
from api.endpoints.corporations import CorporationController
from api.endpoints.custom_fields import CustomFieldController
from api.endpoints.deals import DealController
from api.endpoints.field_groups import FieldGroupController
from api.endpoints.filters import FilterController
from api.endpoints.health import HealthController
from api.endpoints.lost_reasons import LostReasonController
from api.endpoints.people import PersonController
from api.endpoints.pipelines import PipelineController
from api.endpoints.tags import TagController
from api.endpoints.users import UserController
from app.common.exceptions import ServiceError

api = NinjaExtraAPI(title="CRM", version="0.0.1", auth=JWTAuth())

api.register_controllers(
    HealthController,
    ThrottledJWTController,
    TokenBlacklistController,
    UserController,
    CompanyController,
    PipelineController,
    TagController,
    PersonController,
    CorporationController,
    DealController,
    LostReasonController,
    CustomFieldController,
    FieldGroupController,
    ActivityTypeController,
    ActivityController,
    FilterController,
)


@api.exception_handler(ServiceError)
def handle_service_error(request: HttpRequest, exc: ServiceError) -> HttpResponse:
    return api.create_response(request, {"detail": exc.detail}, status=exc.status_code)
