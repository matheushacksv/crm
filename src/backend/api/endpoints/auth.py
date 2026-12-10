from ninja_extra import ControllerBase, api_controller
from ninja_extra.permissions import AllowAny
from ninja_jwt.controller import TokenBlackListController


@api_controller("/token", permissions=[AllowAny], tags=["token"], auth=None)
class TokenBlacklistController(ControllerBase, TokenBlackListController):
    """Logout: ``POST /api/token/blacklist`` with ``{"refresh": ...}``."""
