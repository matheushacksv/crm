from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Any, Literal

from ninja import FilterLookup, Schema
from pydantic import Field, StringConstraints, model_validator

from app.common.filters import TenantFilter
from app.deals.models import Currency, DealStatus
from app.deals.services import OTHER_LOST_REASONS
from app.people.schemas import TagRefOut
from app.tags.schemas import TagChange

DealName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
LostReason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
Money = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]


class DealCondition(Schema):
    """One condition of the filter language; the rules live in `app.deals.conditions`."""

    entity: Literal["deal", "person", "corporation"]
    field: str
    operator: str
    value: Any = None


class DealConditions(Schema):
    all: list[DealCondition] = Field(default_factory=list, max_length=20)
    any: list[DealCondition] = Field(default_factory=list, max_length=20)


class DealIn(Schema):
    name: DealName
    pipeline_id: int
    stage_id: int
    value: Money = Decimal("0")
    currency: Currency = Currency.BRL
    person_id: int | None = None
    corporation_id: int | None = None
    owner_id: int | None = None
    tag_ids: list[int] = Field(default_factory=list)
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class DealPatch(Schema):
    """Send only what changes. `owner_id`, `person_id` and `corporation_id` accept null."""

    name: DealName | None = None
    value: Money | None = None
    currency: Currency | None = None
    pipeline_id: int | None = None
    stage_id: int | None = None
    person_id: int | None = None
    corporation_id: int | None = None
    owner_id: int | None = None
    tag_ids: list[int] | None = None
    status: DealStatus | None = None
    lost_reason: LostReason | None = None
    lost_reason_detail: LostReason | None = None
    lost_note: str | None = None
    custom_fields: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _reject_null(self) -> "DealPatch":
        nullable = {"owner_id", "person_id", "corporation_id"}
        for field in self.model_fields_set - nullable:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class DealSelection(Schema):
    """Which deals a bulk action targets: explicit `ids`, or `all` that match the list."""

    ids: list[int] | None = None
    all: bool = False
    pipeline_id: int | None = None
    conditions: DealConditions | None = None
    search: str | None = None
    exclude_ids: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_mode(self) -> "DealSelection":
        select_all_args = (self.pipeline_id, self.conditions, self.search, self.exclude_ids)
        if self.ids is not None:
            if not self.ids:
                raise ValueError("ids cannot be empty.")
            if self.all or any(arg for arg in select_all_args if arg is not None):
                raise ValueError("Send either ids or all, not both.")
        elif not self.all:
            raise ValueError("Send either ids or all.")
        return self


class DealBulkChanges(Schema):
    """Like `DealPatch` without `name`, with `tags` instead of `tag_ids`."""

    value: Money | None = None
    currency: Currency | None = None
    pipeline_id: int | None = None
    stage_id: int | None = None
    person_id: int | None = None
    corporation_id: int | None = None
    owner_id: int | None = None
    tags: TagChange | None = None
    status: DealStatus | None = None
    lost_reason: LostReason | None = None
    lost_reason_detail: LostReason | None = None
    lost_note: str | None = None
    custom_fields: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> "DealBulkChanges":
        if not self.model_fields_set:
            raise ValueError("Send at least one change.")
        nullable = {"owner_id", "person_id", "corporation_id"}
        for field in self.model_fields_set - nullable:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class DealBulkUpdateIn(Schema):
    selection: DealSelection
    changes: DealBulkChanges


class DealBulkDeleteIn(Schema):
    selection: DealSelection


class DealBulkOut(Schema):
    count: int


class StageEntryOut(Schema):
    stage_id: int
    entered_at: datetime

    @staticmethod
    def resolve_entered_at(obj: Any) -> datetime:
        return obj.pgh_created_at


class DealOut(Schema):
    id: int
    name: str
    value: Decimal
    currency: str
    status: str
    lost_reason: str
    lost_reason_detail: str
    lost_note: str
    pipeline_id: int
    stage_id: int
    person_id: int | None
    person_name: str | None
    corporation_id: int | None
    corporation_name: str | None
    owner_id: int | None
    owner_name: str | None
    tags: list[TagRefOut]
    custom_fields: dict[str, Any]
    won_at: datetime | None
    lost_at: datetime | None
    closed_at: datetime | None
    stage_changed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    activities_count: int
    done_activities_count: int
    pending_activities_count: int
    email_messages_count: int
    next_activity_at: datetime | None
    next_activity_date: date | None
    next_activity_time: time | None
    last_activity_at: datetime | None
    last_email_received_at: datetime | None
    last_email_sent_at: datetime | None
    last_activity_updated_at: datetime | None
    last_activity_deleted_at: datetime | None
    last_activity_updated_by_id: int | None
    last_activity_deleted_by_id: int | None

    @staticmethod
    def resolve_tags(obj):
        return obj.tags.all()

    # Names for the kanban card, so the client needs no extra request per card.
    @staticmethod
    def resolve_person_name(obj):
        return obj.person.name if obj.person else None

    @staticmethod
    def resolve_corporation_name(obj):
        return obj.corporation.name if obj.corporation else None

    @staticmethod
    def resolve_owner_name(obj):
        return (obj.owner.name or obj.owner.email) if obj.owner else None


class LostReasonOut(Schema):
    id: int
    name: str
    is_other: bool

    @staticmethod
    def resolve_is_other(obj):
        return obj.name.casefold() in OTHER_LOST_REASONS


LostReasonName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]


class LostReasonIn(Schema):
    name: LostReasonName


class LostReasonPatch(Schema):
    name: LostReasonName


class LostReasonOrderIn(Schema):
    reason_ids: list[int]


class StageSummaryOut(Schema):
    stage_id: int
    count: int
    total_value: Decimal


class DealFilter(TenantFilter):
    status: Annotated[DealStatus | None, FilterLookup("status")] = None
    pipeline_id: Annotated[int | None, FilterLookup("pipeline_id")] = None
    stage_id: Annotated[int | None, FilterLookup("stage_id")] = None
    person_id: Annotated[int | None, FilterLookup("person_id")] = None
    corporation_id: Annotated[int | None, FilterLookup("corporation_id")] = None
    owner_id: Annotated[int | None, FilterLookup("owner_id")] = None
    tag_id: Annotated[int | None, FilterLookup("tags__id")] = None
    value_min: Annotated[Decimal | None, FilterLookup("value__gte")] = None
    value_max: Annotated[Decimal | None, FilterLookup("value__lte")] = None
