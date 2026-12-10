from uuid import UUID

from ninja import Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.pagination import paginated
from app.companies import services
from app.companies.schemas import (
    CompanyIn,
    CompanyOut,
    CompanyPatch,
    MemberIn,
    MemberOut,
    MemberRoleIn,
    TransferOwnershipIn,
)


@api_controller("/companies", tags=["companies"], permissions=[IsAuthenticated])
class CompanyController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    # ---------- Company ----------

    @route.get("", response=PaginatedResponseSchema[CompanyOut], url_name="company-list")
    @paginated()
    def list_companies(self):
        return services.list_memberships(self.current_user)

    @route.post("", response={201: CompanyOut}, url_name="company-create")
    def create_company(self, payload: CompanyIn):
        membership = services.create_company(owner=self.current_user, name=payload.name)
        return Status(201, membership)

    @route.get("/{company_id}", response=CompanyOut, url_name="company-detail")
    def get_company(self, company_id: UUID):
        return services.get_membership(self.current_user, company_id)

    @route.patch("/{company_id}", response=CompanyOut, url_name="company-update")
    def update_company(self, company_id: UUID, payload: CompanyPatch):
        actor = services.get_membership(self.current_user, company_id)
        services.update_company(actor=actor, **payload.dict(exclude_unset=True, exclude_none=True))
        return actor

    @route.delete("/{company_id}", response={204: None}, url_name="company-delete")
    def delete_company(self, company_id: UUID):
        services.deactivate_company(actor=services.get_membership(self.current_user, company_id))
        return Status(204, None)

    # ---------- Members ----------

    @route.get(
        "/{company_id}/members",
        response=PaginatedResponseSchema[MemberOut],
        url_name="member-list",
    )
    @paginated()
    def list_members(self, company_id: UUID):
        return services.list_members(services.get_membership(self.current_user, company_id))

    @route.post("/{company_id}/members", response={201: MemberOut}, url_name="member-add")
    def add_member(self, company_id: UUID, payload: MemberIn):
        actor = services.get_membership(self.current_user, company_id)
        member = services.add_member(actor=actor, email=payload.email, role=payload.role)
        return Status(201, member)

    @route.patch("/{company_id}/members/{user_id}", response=MemberOut, url_name="member-update")
    def change_member_role(self, company_id: UUID, user_id: int, payload: MemberRoleIn):
        actor = services.get_membership(self.current_user, company_id)
        target = services.get_member(actor, user_id)
        services.change_role(actor=actor, target=target, role=payload.role)
        return target

    @route.delete("/{company_id}/members/{user_id}", response={204: None}, url_name="member-remove")
    def remove_member(self, company_id: UUID, user_id: int):
        actor = services.get_membership(self.current_user, company_id)
        services.remove_member(actor=actor, target=services.get_member(actor, user_id))
        return Status(204, None)

    @route.post(
        "/{company_id}/transfer-ownership",
        response=MemberOut,
        url_name="company-transfer-ownership",
    )
    def transfer_ownership(self, company_id: UUID, payload: TransferOwnershipIn):
        actor = services.get_membership(self.current_user, company_id)
        target = services.get_member(actor, payload.user_id)
        services.transfer_ownership(actor=actor, target=target)
        return target
