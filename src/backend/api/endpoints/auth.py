from ninja_extra import ControllerBase, api_controller, http_post
from ninja_extra.permissions import AllowAny
from ninja_extra.throttling import throttle
from ninja_jwt.controller import (
    TokenBlackListController,
    TokenObtainPairController,
    TokenVerificationController,
)
from ninja_jwt.schema_control import SchemaControl
from ninja_jwt.settings import api_settings

from api.throttling import LoginThrottle

schema = SchemaControl(api_settings)


@api_controller("/token", permissions=[AllowAny], tags=["token"], auth=None)
class ThrottledJWTController(
    ControllerBase, TokenVerificationController, TokenObtainPairController
):
    """`NinjaJWTDefaultController` with rate limiting on pair and refresh.

    Same URLs and url_names as the library controller. Pair and refresh share the
    `login` bucket (per IP); verify is not throttled.
    """

    auto_import = False

    @http_post(
        "/pair",
        response=schema.obtain_pair_schema.get_response_schema(),
        url_name="token_obtain_pair",
        operation_id="token_obtain_pair",
    )
    @throttle(LoginThrottle)
    def obtain_token(self, user_token: schema.obtain_pair_schema):  # type: ignore[name-defined]  # runtime schema class, same as ninja_jwt
        user_token.check_user_authentication_rule()
        return user_token.to_response_schema()

    @http_post(
        "/refresh",
        response=schema.obtain_pair_refresh_schema.get_response_schema(),
        url_name="token_refresh",
        operation_id="token_refresh",
    )
    @throttle(LoginThrottle)
    def refresh_token(self, refresh_token: schema.obtain_pair_refresh_schema):  # type: ignore[name-defined]  # runtime schema class, same as ninja_jwt
        return refresh_token.to_response_schema()


@api_controller("/token", permissions=[AllowAny], tags=["token"], auth=None)
class TokenBlacklistController(ControllerBase, TokenBlackListController):
    """Logout: ``POST /api/token/blacklist`` with ``{"refresh": ...}``."""
