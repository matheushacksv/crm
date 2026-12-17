from datetime import datetime
from typing import Annotated, Any

from ninja import FilterLookup, Schema
from pydantic import Field, StringConstraints, model_validator

from app.common.contacts import EmailType, PhoneType
from app.common.filters import TenantFilter
from app.tags.schemas import TagChange

PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Cpf = Annotated[str, StringConstraints(max_length=14)]
# email-validator is not installed: the service validates the format.
EmailAddress = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)
]
PhoneNumber = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


class PhoneIn(Schema):
    number: PhoneNumber
    type: PhoneType = PhoneType.MOBILE
    is_primary: bool = False


class EmailIn(Schema):
    email: EmailAddress
    type: EmailType = EmailType.WORK
    is_primary: bool = False


class PersonIn(Schema):
    name: PersonName
    cpf: Cpf = ""
    owner_id: int | None = None
    corporation_id: int | None = None
    tag_ids: list[int] = Field(default_factory=list)
    phones: list[PhoneIn] = Field(default_factory=list)
    emails: list[EmailIn] = Field(default_factory=list)
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class PersonPatch(Schema):
    """Send only what changes. Lists replace the whole list; null owner_id/corporation_id clears."""

    name: PersonName | None = None
    cpf: Cpf | None = None
    owner_id: int | None = None
    corporation_id: int | None = None
    tag_ids: list[int] | None = None
    phones: list[PhoneIn] | None = None
    emails: list[EmailIn] | None = None
    custom_fields: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _reject_null(self) -> "PersonPatch":
        for field in self.model_fields_set - {"owner_id", "corporation_id"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class PhoneOut(Schema):
    number: str
    type: str
    is_primary: bool


class EmailOut(Schema):
    email: str
    type: str
    is_primary: bool


class TagRefOut(Schema):
    id: int
    name: str
    color: str


class PersonOut(Schema):
    id: int
    name: str
    first_name: str
    last_name: str
    cpf: str
    owner_id: int | None
    owner_name: str | None
    corporation_id: int | None
    corporation_name: str | None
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
    def resolve_corporation_name(obj):
        return obj.corporation.name if obj.corporation else None

    @staticmethod
    def resolve_tags(obj):
        return obj.tags.all()

    @staticmethod
    def resolve_phones(obj):
        return obj.phones.all()

    @staticmethod
    def resolve_emails(obj):
        return obj.emails.all()


class PersonFilter(TenantFilter):
    owner_id: Annotated[int | None, FilterLookup("owner_id")] = None
    tag_id: Annotated[int | None, FilterLookup("tags__id")] = None
    corporation_id: Annotated[int | None, FilterLookup("corporation_id")] = None


class PersonSelection(Schema):
    """Which people a bulk action targets: explicit `ids`, or `all` that match the list."""

    ids: list[int] | None = None
    all: bool = False
    search: str | None = None
    exclude_ids: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_mode(self) -> "PersonSelection":
        if self.ids is not None:
            if not self.ids:
                raise ValueError("ids cannot be empty.")
            if self.all or self.search is not None or self.exclude_ids:
                raise ValueError("Send either ids or all, not both.")
        elif not self.all:
            raise ValueError("Send either ids or all.")
        return self


class PersonBulkChanges(Schema):
    owner_id: int | None = None
    corporation_id: int | None = None
    tags: TagChange | None = None
    custom_fields: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> "PersonBulkChanges":
        if not self.model_fields_set:
            raise ValueError("Send at least one change.")
        for field in ("tags", "custom_fields"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class PersonBulkUpdateIn(Schema):
    selection: PersonSelection
    changes: PersonBulkChanges


class PersonBulkDeleteIn(Schema):
    selection: PersonSelection


class PersonBulkOut(Schema):
    count: int
