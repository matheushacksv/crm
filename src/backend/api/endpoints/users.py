from ninja import Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.throttling import throttle

from api.endpoints.base import BaseController
from api.throttling import SignupThrottle
from app.accounts import services
from app.accounts.schemas import ChangePasswordIn, UserOut, UserPatch, UserRegisterIn


@api_controller("/users", tags=["users"])
class UserController(BaseController):
    @route.post("", response={201: UserOut}, auth=None, url_name="user-register")
    @throttle(SignupThrottle)
    def register(self, payload: UserRegisterIn):
        user = services.register_user(
            email=payload.email, password=payload.password, name=payload.name
        )
        return Status(201, user)

    @route.get("/me", response=UserOut, permissions=[IsAuthenticated], url_name="user-me")
    def me(self):
        return self.current_user

    @route.patch("/me", response=UserOut, permissions=[IsAuthenticated], url_name="user-me-update")
    def update_me(self, payload: UserPatch):
        user = self.current_user
        if "name" in payload.model_fields_set:
            services.update_profile(user, name=payload.name)
        return user

    @route.post(
        "/me/change-password",
        response={204: None},
        permissions=[IsAuthenticated],
        url_name="user-change-password",
    )
    def change_password(self, payload: ChangePasswordIn):
        services.change_password(
            self.current_user,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
        return Status(204, None)

    @route.delete(
        "/me", response={204: None}, permissions=[IsAuthenticated], url_name="user-me-delete"
    )
    def delete_me(self):
        services.deactivate_user(self.current_user)
        return Status(204, None)
