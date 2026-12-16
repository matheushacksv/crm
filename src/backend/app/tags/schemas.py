from datetime import datetime
from typing import Annotated, Literal

from ninja import FilterLookup, Schema
from pydantic import StringConstraints, model_validator

from app.common.filters import TenantFilter
from app.tags.models import TagEntity

TagName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
TagColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class TagIn(Schema):
    name: TagName
    color: TagColor = "#808080"
    entity: TagEntity = TagEntity.PERSON


class TagPatch(Schema):
    """Send only what changes."""

    name: TagName | None = None
    color: TagColor | None = None

    @model_validator(mode="after")
    def _reject_null(self) -> "TagPatch":
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class TagOut(Schema):
    id: int
    name: str
    color: str
    entity: str
    created_at: datetime
    updated_at: datetime


class TagFilter(TenantFilter):
    entity: Annotated[TagEntity | None, FilterLookup("entity")] = None


class TagChange(Schema):
    """Bulk tag edit shared by the deal and person bulk updates."""

    mode: Literal["add", "remove", "replace"]
    ids: list[int]
