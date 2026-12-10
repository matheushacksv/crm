from datetime import datetime
from typing import Annotated
from uuid import UUID

from ninja import FilterSchema, Schema
from pydantic import StringConstraints

from app.companies.models import Membership, Role

CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class CompanyIn(Schema):
    name: CompanyName


class CompanyPatch(Schema):
    name: CompanyName | None = None


class CompanyOut(Schema):
    id: UUID
    name: str
    role: Role
    created_at: datetime
    updated_at: datetime

    # Built from a Membership: company fields + the requester's role in it.
    @staticmethod
    def resolve_id(obj: Membership) -> UUID:
        return obj.company.id

    @staticmethod
    def resolve_name(obj: Membership) -> str:
        return obj.company.name

    @staticmethod
    def resolve_created_at(obj: Membership) -> datetime:
        return obj.company.created_at

    @staticmethod
    def resolve_updated_at(obj: Membership) -> datetime:
        return obj.company.updated_at


MemberEmail = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=254)
]


class MemberIn(Schema):
    email: MemberEmail
    role: Role = Role.MEMBER


class MemberFilter(FilterSchema):
    role: Role | None = None


class MemberRoleIn(Schema):
    role: Role


class TransferOwnershipIn(Schema):
    user_id: int


class MemberOut(Schema):
    user_id: int
    email: str
    name: str | None
    role: Role
    joined_at: datetime

    @staticmethod
    def resolve_email(obj: Membership) -> str:
        return obj.user.email

    @staticmethod
    def resolve_name(obj: Membership) -> str | None:
        return obj.user.name

    @staticmethod
    def resolve_joined_at(obj: Membership) -> datetime:
        return obj.created_at
