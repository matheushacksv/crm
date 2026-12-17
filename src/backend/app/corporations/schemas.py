from datetime import datetime
from typing import Annotated, Any

from ninja import FilterLookup, Schema
from pydantic import Field, StringConstraints, model_validator

from app.common.filters import TenantFilter
from app.people.schemas import EmailIn, EmailOut, PersonSelection, PhoneIn, PhoneOut, TagRefOut
from app.tags.schemas import TagChange

CorporationName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]
Cnpj = Annotated[str, StringConstraints(max_length=18)]
Website = Annotated[str, StringConstraints(max_length=200)]
Segment = Annotated[str, StringConstraints(max_length=100)]
ZipCode = Annotated[str, StringConstraints(max_length=9)]
Street = Annotated[str, StringConstraints(max_length=255)]
Number = Annotated[str, StringConstraints(max_length=20)]
ShortText = Annotated[str, StringConstraints(max_length=100)]
State = Annotated[str, StringConstraints(max_length=2)]


class CorporationIn(Schema):
    name: CorporationName
    cnpj: Cnpj = ""
    website: Website = ""
    segment: Segment = ""
    zip_code: ZipCode = ""
    street: Street = ""
    number: Number = ""
    complement: ShortText = ""
    neighborhood: ShortText = ""
    city: ShortText = ""
    state: State = ""
    owner_id: int | None = None
    tag_ids: list[int] = Field(default_factory=list)
    phones: list[PhoneIn] = Field(default_factory=list)
    emails: list[EmailIn] = Field(default_factory=list)
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class CorporationPatch(Schema):
    """Send only what changes. Lists replace the whole list; `owner_id: null` clears the owner."""

    name: CorporationName | None = None
    cnpj: Cnpj | None = None
    website: Website | None = None
    segment: Segment | None = None
    zip_code: ZipCode | None = None
    street: Street | None = None
    number: Number | None = None
    complement: ShortText | None = None
    neighborhood: ShortText | None = None
    city: ShortText | None = None
    state: State | None = None
    owner_id: int | None = None
    tag_ids: list[int] | None = None
    phones: list[PhoneIn] | None = None
    emails: list[EmailIn] | None = None
    custom_fields: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _reject_null(self) -> "CorporationPatch":
        for field in self.model_fields_set - {"owner_id"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class CorporationOut(Schema):
    id: int
    name: str
    cnpj: str
    website: str
    segment: str
    zip_code: str
    street: str
    number: str
    complement: str
    neighborhood: str
    city: str
    state: str
    owner_id: int | None
    owner_name: str | None
    people_count: int
    tags: list[TagRefOut]
    phones: list[PhoneOut]
    emails: list[EmailOut]
    custom_fields: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    open_deals_count: int
    won_deals_count: int
    lost_deals_count: int
    closed_deals_count: int
    activities_count: int
    done_activities_count: int
    pending_activities_count: int
    email_messages_count: int
    next_activity_at: datetime | None
    last_activity_at: datetime | None
    last_email_received_at: datetime | None
    last_email_sent_at: datetime | None
    last_activity_updated_at: datetime | None
    last_activity_deleted_at: datetime | None
    last_activity_updated_by_id: int | None
    last_activity_deleted_by_id: int | None

    @staticmethod
    def resolve_owner_name(obj):
        return (obj.owner.name or obj.owner.email) if obj.owner else None

    @staticmethod
    def resolve_tags(obj):
        return obj.tags.all()

    @staticmethod
    def resolve_phones(obj):
        return obj.phones.all()

    @staticmethod
    def resolve_emails(obj):
        return obj.emails.all()


class CorporationFilter(TenantFilter):
    owner_id: Annotated[int | None, FilterLookup("owner_id")] = None
    tag_id: Annotated[int | None, FilterLookup("tags__id")] = None
    state: Annotated[str | None, FilterLookup("state")] = None
    city: Annotated[str | None, FilterLookup("city__iexact")] = None


class CorporationSelection(PersonSelection):
    """Which corporations a bulk action targets: explicit `ids`, or `all` that match the list."""


class CorporationBulkChanges(Schema):
    website: Website | None = None
    segment: Segment | None = None
    zip_code: ZipCode | None = None
    street: Street | None = None
    number: Number | None = None
    complement: ShortText | None = None
    neighborhood: ShortText | None = None
    city: ShortText | None = None
    state: State | None = None
    owner_id: int | None = None
    tags: TagChange | None = None
    custom_fields: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> "CorporationBulkChanges":
        if not self.model_fields_set:
            raise ValueError("Send at least one change.")
        for field in self.model_fields_set - {"owner_id"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class CorporationBulkUpdateIn(Schema):
    selection: CorporationSelection
    changes: CorporationBulkChanges


class CorporationBulkDeleteIn(Schema):
    selection: CorporationSelection


class CorporationBulkOut(Schema):
    count: int
