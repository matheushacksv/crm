from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from ninja import FilterSchema, Schema
from pydantic import Field, StringConstraints, field_validator

from app.companies.models import Membership, Role, default_deal_card, default_deal_sidebar

CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


DealCardField = Literal["tags", "contact", "owner", "value"]
DealTooltipField = Literal[
    "tags", "value", "contact", "owner", "stage_time", "created_at", "updated_at"
]


class DealCardLayout(Schema):
    """Deal fields shown on funnel cards and tooltips (the title is always shown)."""

    card: list[DealCardField]
    tooltip: list[DealTooltipField]

    @field_validator("card", "tooltip")
    @classmethod
    def no_duplicates(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Fields must not repeat.")
        return value


# Keys are chosen by the frontend and opaque here (unknown ones are ignored when rendering).
SidebarKey = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_:]{1,100}$")]


def _no_repeats(value: list[str]) -> list[str]:
    if len(set(value)) != len(value):
        raise ValueError("Keys must not repeat.")
    return value


class SidebarSectionFields(Schema):
    order: Annotated[list[SidebarKey], Field(max_length=200, default_factory=list)]
    hidden: Annotated[list[SidebarKey], Field(max_length=200, default_factory=list)]

    _no_repeats = field_validator("order", "hidden")(_no_repeats)


class DealSidebarLayout(Schema):
    """Left column of the deal page: section order and each section's field order/hidden."""

    sections: Annotated[list[SidebarKey], Field(max_length=100, default_factory=list)]
    fields: Annotated[
        dict[SidebarKey, SidebarSectionFields], Field(max_length=100, default_factory=dict)
    ]

    _no_repeats = field_validator("sections")(_no_repeats)


class CompanyIn(Schema):
    name: CompanyName


class CompanyPatch(Schema):
    name: CompanyName | None = None
    deal_card: DealCardLayout | None = None
    deal_sidebar: DealSidebarLayout | None = None


class CompanyOut(Schema):
    id: UUID
    name: str
    role: Role
    deal_card: DealCardLayout
    deal_sidebar: DealSidebarLayout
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
    def resolve_deal_card(obj: Membership) -> DealCardLayout:
        # A stored dict missing a key falls back to the default for that key.
        return DealCardLayout(**{**default_deal_card(), **obj.company.deal_card})

    @staticmethod
    def resolve_deal_sidebar(obj: Membership) -> DealSidebarLayout:
        return DealSidebarLayout(**{**default_deal_sidebar(), **obj.company.deal_sidebar})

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
