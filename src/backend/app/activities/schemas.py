from datetime import date, datetime, time
from typing import Annotated, Literal

from django.db.models import Q
from ninja import FilterLookup, Schema
from pydantic import Field, StringConstraints, model_validator

from app.activities.models import Icon
from app.common.filters import TenantFilter

TypeName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Location = Annotated[str, StringConstraints(max_length=255)]
PriorityValue = Literal["", "low", "medium", "high"]
ReminderValue = Literal[60, 30, 15, 10, 5]
Minutes = Annotated[int, Field(ge=1)]


def _reject_null(schema: Schema, nullable: set[str]) -> None:
    for field in schema.model_fields_set - nullable:
        if getattr(schema, field) is None:
            raise ValueError(f"{field} cannot be null.")


class ActivityTypeIn(Schema):
    name: TypeName
    icon: Icon
    position: int | None = Field(default=None, ge=0)


class ActivityTypePatch(Schema):
    name: TypeName | None = None
    icon: Icon | None = None
    position: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @model_validator(mode="after")
    def _reject_null(self) -> "ActivityTypePatch":
        _reject_null(self, set())
        return self


class ActivityTypeOut(Schema):
    id: int
    name: str
    icon: str
    position: int
    is_active: bool


class ActivityTypeRefOut(Schema):
    id: int
    name: str
    icon: str


class ParticipantOut(Schema):
    id: int
    name: str


class ActivityIn(Schema):
    deal_id: int
    type_id: int
    subject: Subject
    due_date: date
    due_time: time | None = None
    duration: Minutes | None = None
    owner_id: int | None = None
    note: str = ""
    priority: PriorityValue = ""
    location: Location = ""
    participant_ids: list[int] = Field(default_factory=list)
    reminder_minutes: ReminderValue | None = None


class ActivityPatch(Schema):
    """Send only what changes. `due_time`, `duration`, `owner_id` and
    `reminder_minutes` accept null (clears them). `deal_id` can't change."""

    type_id: int | None = None
    subject: Subject | None = None
    due_date: date | None = None
    due_time: time | None = None
    duration: Minutes | None = None
    owner_id: int | None = None
    note: str | None = None
    priority: PriorityValue | None = None
    location: Location | None = None
    participant_ids: list[int] | None = None
    reminder_minutes: ReminderValue | None = None
    done: bool | None = None
    pinned: bool | None = None

    @model_validator(mode="after")
    def _reject_null(self) -> "ActivityPatch":
        _reject_null(self, {"due_time", "duration", "owner_id", "reminder_minutes"})
        return self


class ActivityOut(Schema):
    id: int
    type: ActivityTypeRefOut
    subject: str
    due_date: date
    due_time: time | None
    duration: int | None
    deal_id: int
    deal_name: str
    person_id: int | None
    person_name: str | None
    corporation_id: int | None
    corporation_name: str | None
    participants: list[ParticipantOut]
    note: str
    priority: str
    location: str
    reminder_minutes: int | None
    remind_at: datetime | None
    done: bool
    done_at: datetime | None
    pinned_at: datetime | None
    owner_id: int | None
    owner_name: str | None
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def resolve_deal_name(obj):
        return obj.deal.name

    @staticmethod
    def resolve_person_name(obj):
        return obj.person.name if obj.person else None

    @staticmethod
    def resolve_corporation_name(obj):
        return obj.corporation.name if obj.corporation else None

    @staticmethod
    def resolve_participants(obj):
        return obj.participants.all()

    @staticmethod
    def resolve_owner_name(obj):
        return (obj.owner.name or obj.owner.email) if obj.owner else None


class ActivityFilter(TenantFilter):
    deal_id: Annotated[int | None, FilterLookup("deal_id")] = None
    person_id: Annotated[int | None, FilterLookup("person_id")] = None
    corporation_id: Annotated[int | None, FilterLookup("corporation_id")] = None
    owner_id: Annotated[int | None, FilterLookup("owner_id")] = None
    type_id: Annotated[int | None, FilterLookup("type_id")] = None
    done: Annotated[bool | None, FilterLookup("done")] = None
    due_after: Annotated[date | None, FilterLookup("due_date__gte")] = None
    due_before: Annotated[date | None, FilterLookup("due_date__lte")] = None
    remind_before: Annotated[datetime | None, FilterLookup("remind_at__lte")] = None
    pinned: bool | None = None

    def filter_pinned(self, value: bool | None) -> Q:
        return Q() if value is None else Q(pinned_at__isnull=not value)


class ReminderSnoozeIn(Schema):
    minutes: Literal[5, 10]
