from datetime import datetime
from typing import Annotated

from ninja import Schema
from pydantic import Field, StringConstraints, model_validator

PipelineName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
StageName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class PipelineIn(Schema):
    name: PipelineName
    stages: Annotated[list[StageName], Field(min_length=1)]


class PipelinePatch(Schema):
    name: PipelineName


class StageIn(Schema):
    name: StageName
    probability: int = Field(100, ge=0, le=100)
    rotting_days: int | None = Field(None, ge=1)
    position: int | None = Field(None, ge=0)


class StagePatch(Schema):
    """Send only what changes. `rotting_days: null` clears it (never rots)."""

    name: StageName | None = None
    probability: int | None = Field(None, ge=0, le=100)
    rotting_days: int | None = Field(None, ge=1)

    @model_validator(mode="after")
    def _reject_null_for_required_fields(self) -> "StagePatch":
        for field in ("name", "probability"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class StageOrderIn(Schema):
    stage_ids: Annotated[list[int], Field(min_length=1)]


class StageOut(Schema):
    id: int
    pipeline_id: int
    name: str
    position: int
    probability: int
    rotting_days: int | None
    created_at: datetime
    updated_at: datetime


class PipelineOut(Schema):
    id: int
    name: str
    stages: list[StageOut]
    created_at: datetime
    updated_at: datetime
