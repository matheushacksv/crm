from ninja_extra import ControllerBase
from ninja_extra.exceptions import NotAuthenticated

from app.accounts.models import User


class BaseController(ControllerBase):
    @property
    def current_user(self) -> User:
        """The authenticated user, typed. Routes guarded by IsAuthenticated
        always have one; anything else is a programming error -> 401."""
        request = self.context.request if self.context else None
        user = getattr(request, "user", None)
        if not isinstance(user, User):
            raise NotAuthenticated()
        return user
