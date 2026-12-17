from datetime import datetime
from typing import Annotated

from ninja import FilterLookup, Schema
from pydantic import ConfigDict, Field, StringConstraints, model_validator

from app.common.filters import TenantFilter
from app.customfields.models import FieldEntity, FieldType, StandardDealFieldKey

FieldName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
OptionLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class OptionIn(Schema):
    """`id` null creates a new option; an existing id relabels/repositions it."""

    id: int | None = None
    label: OptionLabel


class FieldIn(Schema):
    entity: FieldEntity
    name: FieldName
    field_type: FieldType
    is_important: bool = False
    required_stage_ids: list[int] = Field(default_factory=list)
    options: list[OptionLabel] = Field(default_factory=list)
    group_id: int | None = None


class FieldPatch(Schema):
    """Send only what changes. `options` is the full desired list, in order;
    options left out are removed. `entity`, `field_type` and `key` are immutable."""

    model_config = ConfigDict(extra="forbid")

    name: FieldName | None = None
    is_important: bool | None = None
    required_stage_ids: list[int] | None = None
    options: list[OptionIn] | None = None
    group_id: int | None = None  # null ungroups

    @model_validator(mode="after")
    def _reject_null_for_required_fields(self) -> "FieldPatch":
        for field in ("name", "is_important", "required_stage_ids", "options"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class FieldOrderIn(Schema):
    entity: FieldEntity
    field_ids: Annotated[list[int], Field(min_length=1)]


class OptionOut(Schema):
    id: int
    label: str
    position: int


class FieldOut(Schema):
    id: int
    entity: FieldEntity
    key: str
    name: str
    field_type: FieldType
    is_important: bool
    required_stage_ids: list[int]
    group_id: int | None
    position: int
    options: list[OptionOut]
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def resolve_required_stage_ids(obj) -> list[int]:
        return sorted(stage.pk for stage in obj.required_stages.all())


class StandardFieldPatch(Schema):
    """Send only what changes (at least one); `required_stage_ids` replaces the set."""

    model_config = ConfigDict(extra="forbid")

    is_important: bool | None = None
    required_stage_ids: list[int] | None = None

    @model_validator(mode="after")
    def _at_least_one_not_null(self) -> "StandardFieldPatch":
        if not self.model_fields_set:
            raise ValueError("Send is_important and/or required_stage_ids.")
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class StandardFieldOut(Schema):
    key: StandardDealFieldKey
    is_important: bool
    required_stage_ids: list[int]


class FieldFilter(TenantFilter):
    entity: Annotated[FieldEntity | None, FilterLookup("entity")] = None
    field_type: Annotated[FieldType | None, FilterLookup("field_type")] = None


class GroupIn(Schema):
    entity: FieldEntity
    name: FieldName


class GroupPatch(Schema):
    name: FieldName


class GroupOrderIn(Schema):
    entity: FieldEntity
    group_ids: Annotated[list[int], Field(min_length=1)]


class GroupOut(Schema):
    id: int
    entity: FieldEntity
    name: str
    position: int
    created_at: datetime
    updated_at: datetime


class GroupFilter(TenantFilter):
    entity: Annotated[FieldEntity | None, FilterLookup("entity")] = None
