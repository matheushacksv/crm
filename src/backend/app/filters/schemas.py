from datetime import datetime
from typing import Annotated, Any

from ninja import Schema
from pydantic import StringConstraints, model_validator

from app.deals.schemas import DealConditions
from app.filters.models import FilterScope, Visibility

FilterName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
FavoriteKey = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_:-]{1,60}$")]


class SavedFilterIn(Schema):
    name: FilterName
    visibility: Visibility = Visibility.PRIVATE
    scope: FilterScope = FilterScope.FUNNEL
    conditions: DealConditions


class SavedFilterPatch(Schema):
    """Send only what changes."""

    name: FilterName | None = None
    visibility: Visibility | None = None
    conditions: DealConditions | None = None

    @model_validator(mode="after")
    def _reject_null(self) -> "SavedFilterPatch":
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class SavedFilterOut(Schema):
    id: int
    name: str
    visibility: str
    scope: str
    conditions: dict[str, Any]
    owner_id: int | None
    owner_name: str | None
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def resolve_owner_name(obj):
        return (obj.owner.name or obj.owner.email) if obj.owner else None


class FavoritesIn(Schema):
    keys: list[FavoriteKey]


class FavoritesOut(Schema):
    keys: list[str]
