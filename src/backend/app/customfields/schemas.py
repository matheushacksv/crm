from datetime import datetime
from typing import Annotated

from ninja import FilterLookup, Schema
from pydantic import ConfigDict, Field, StringConstraints, model_validator

from app.common.filters import TenantFilter
from app.customfields.models import FieldEntity, FieldType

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
    is_required: bool = False
    options: list[OptionLabel] = Field(default_factory=list)


class FieldPatch(Schema):
    """Send only what changes. `options` is the full desired list, in order;
    options left out are removed. `entity`, `field_type` and `key` are immutable."""

    model_config = ConfigDict(extra="forbid")

    name: FieldName | None = None
    is_required: bool | None = None
    options: list[OptionIn] | None = None

    @model_validator(mode="after")
    def _reject_null_for_required_fields(self) -> "FieldPatch":
        for field in ("name", "is_required", "options"):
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
    is_required: bool
    position: int
    options: list[OptionOut]
    created_at: datetime
    updated_at: datetime


class FieldFilter(TenantFilter):
    entity: Annotated[FieldEntity | None, FilterLookup("entity")] = None
    field_type: Annotated[FieldType | None, FilterLookup("field_type")] = None
