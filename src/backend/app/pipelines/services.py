"""Pipeline and stage business rules.

Any active member can read; only owners and admins (`Membership.can_manage`)
can write. All reads go through `for_tenant` / `get_for_tenant`.
"""

from collections.abc import Sequence
from typing import Any

import pghistory
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, QuerySet
from django.utils import timezone

from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Membership
from app.companies.tenancy import get_for_tenant
from app.deals.models import Deal
from app.pipelines.models import Pipeline, Stage
from app.realtime.services import notify

DUPLICATE_NAME = "A pipeline with this name already exists."
LAST_STAGE = "A pipeline must have at least one stage."
LAST_PIPELINE = "A company must have at least one pipeline."
PIPELINE_HAS_DEALS = "This pipeline has deals. Move or delete them first."
STAGE_HAS_DEALS = "This stage has deals. Move or delete them first."
MOVE_TARGET_SAME = "Choose a different stage to move the deals to."
STAGE_FIELDS = frozenset({"name", "probability", "rotting_days"})

# Seeded into every new company so the funnel works out of the box.
DEFAULT_PIPELINE_NAME = "Vendas"
DEFAULT_STAGES: tuple[tuple[str, int], ...] = (
    ("Qualificado", 10),
    ("Contato feito", 20),
    ("Demo agendada", 40),
    ("Proposta feita", 60),
    ("Negociação iniciada", 80),
)


# ---------- helpers ----------


def _require_manager(actor: Membership) -> None:
    if not actor.can_manage:
        raise NotAllowed("Only owners and admins can manage pipelines.")


def _clean_name(name: str, *, what: str) -> str:
    name = name.strip()
    if not name:
        raise InvalidData(f"The {what} name cannot be blank.")
    return name


def _validate_probability(probability: int) -> None:
    if not 0 <= probability <= 100:
        raise InvalidData("probability must be between 0 and 100.")


def _validate_rotting_days(rotting_days: int | None) -> None:
    if rotting_days is not None and rotting_days < 1:
        raise InvalidData("rotting_days must be at least 1.")


def _name_taken(actor: Membership, name: str, *, exclude_id: int | None = None) -> bool:
    taken = Pipeline.objects.for_tenant(actor).filter(name=name)
    if exclude_id is not None:
        taken = taken.exclude(pk=exclude_id)
    return taken.exists()


def _find_pipeline(actor: Membership, pipeline_id: int) -> Pipeline:
    return get_for_tenant(Pipeline, actor, pipeline_id)


def _lock_pipeline(actor: Membership, pipeline_id: int) -> Pipeline:
    """Fetch the pipeline locking its row (serializes position changes)."""
    _find_pipeline(actor, pipeline_id)  # NotFound for other tenants / deleted
    return Pipeline.objects.for_tenant(actor).select_for_update().get(pk=pipeline_id)


def _alive_stages(actor: Membership, pipeline: Pipeline) -> QuerySet[Stage]:
    return Stage.objects.for_tenant(actor).filter(pipeline=pipeline).order_by("position", "pk")


def _alive_stages_of(pipeline: Pipeline) -> QuerySet[Stage]:
    return Stage.all_objects.filter(pipeline=pipeline, deleted_at__isnull=True).order_by(
        "position", "pk"
    )


def _pushed(company_id: Any, pipeline_id: int) -> None:
    """Tell the company's open funnels the pipeline or its stages changed (they refetch)."""
    notify(company_id, "pipeline", pipeline_id=pipeline_id)


def _renumber(stages: Sequence[Stage]) -> None:
    now = timezone.now()
    changed = []
    for index, stage in enumerate(stages):
        if stage.position != index:
            stage.position = index
            stage.updated_at = now
            changed.append(stage)
    if changed:
        Stage.objects.bulk_update(changed, ["position", "updated_at"])


# ---------- pipelines ----------


def list_pipelines(actor: Membership) -> QuerySet[Pipeline]:
    """Pipelines with their alive stages prefetched (no N+1 when serialized)."""
    stages = Prefetch("stages", queryset=Stage.objects.order_by("position", "pk"))
    return Pipeline.objects.for_tenant(actor).prefetch_related(stages)


def get_pipeline(actor: Membership, pipeline_id: int) -> Pipeline:
    pipeline = list_pipelines(actor).filter(pk=pipeline_id).first()
    if pipeline is None:
        # Same error as get_for_tenant: other tenants / deleted look identical.
        raise NotFound("Pipeline not found.")
    return pipeline


@transaction.atomic
def create_pipeline(*, actor: Membership, name: str, stages: Sequence[str]) -> Pipeline:
    _require_manager(actor)
    name = _clean_name(name, what="pipeline")
    stage_names = [_clean_name(s, what="stage") for s in stages]
    if not stage_names:
        raise InvalidData(LAST_STAGE)
    if _name_taken(actor, name):
        raise Conflict(DUPLICATE_NAME)
    try:
        with transaction.atomic():
            pipeline = Pipeline.objects.create(company=actor.company, name=name)
    except IntegrityError:
        raise Conflict(DUPLICATE_NAME) from None
    for position, stage_name in enumerate(stage_names):
        Stage.objects.create(
            company=actor.company, pipeline=pipeline, name=stage_name, position=position
        )
    _pushed(pipeline.company_id, pipeline.pk)
    return pipeline


@transaction.atomic
def create_default_pipeline(company: Company) -> Pipeline:
    """Staff-level (no actor): seed a new company's first pipeline."""
    pipeline = Pipeline.objects.create(company=company, name=DEFAULT_PIPELINE_NAME)
    for position, (name, probability) in enumerate(DEFAULT_STAGES):
        Stage.objects.create(
            company=company,
            pipeline=pipeline,
            name=name,
            probability=probability,
            position=position,
        )
    return pipeline


@transaction.atomic
def duplicate_pipeline(*, actor: Membership, pipeline_id: int) -> Pipeline:
    """Copy a pipeline's alive stages (no deals) under a free "(cópia)" name."""
    _require_manager(actor)
    source = _find_pipeline(actor, pipeline_id)
    name, copy = None, 1
    while name is None or _name_taken(actor, name):
        suffix = " (cópia)" if copy == 1 else f" (cópia {copy})"
        name = source.name[: 100 - len(suffix)].rstrip() + suffix
        copy += 1
    try:
        with transaction.atomic():
            pipeline = Pipeline.objects.create(company=actor.company, name=name)
    except IntegrityError:  # lost a race for the same name
        raise Conflict(DUPLICATE_NAME) from None
    for stage in _alive_stages(actor, source):
        Stage.objects.create(
            company=actor.company,
            pipeline=pipeline,
            name=stage.name,
            probability=stage.probability,
            rotting_days=stage.rotting_days,
            position=stage.position,
        )
    _pushed(pipeline.company_id, pipeline.pk)
    return pipeline


def update_pipeline(*, actor: Membership, pipeline_id: int, name: str) -> Pipeline:
    _require_manager(actor)
    name = _clean_name(name, what="pipeline")
    pipeline = _find_pipeline(actor, pipeline_id)
    if _name_taken(actor, name, exclude_id=pipeline.pk):
        raise Conflict(DUPLICATE_NAME)
    pipeline.name = name
    try:
        with transaction.atomic():
            pipeline.save(update_fields=["name", "updated_at"])
    except IntegrityError:
        raise Conflict(DUPLICATE_NAME) from None
    _pushed(pipeline.company_id, pipeline.pk)
    return pipeline


def delete_pipeline(*, actor: Membership, pipeline_id: int) -> None:
    _require_manager(actor)
    soft_delete_pipeline(_find_pipeline(actor, pipeline_id))


@transaction.atomic
def soft_delete_pipeline(pipeline: Pipeline) -> None:
    """Staff-level (no actor): used by the API and the admin. The pipeline and its
    alive stages share one timestamp so a restore knows which stages went with it.
    Refused while the pipeline has deals (any status; deleted deals don't count)."""
    if not Pipeline.objects.for_company(pipeline.company_id).exclude(pk=pipeline.pk).exists():
        raise Conflict(LAST_PIPELINE)
    if Deal.objects.filter(pipeline_id=pipeline.pk).exists():
        raise Conflict(PIPELINE_HAS_DEALS)
    now = timezone.now()
    Stage.all_objects.filter(pipeline=pipeline, deleted_at__isnull=True).update(
        deleted_at=now, updated_at=now
    )
    Pipeline.all_objects.filter(pk=pipeline.pk).update(deleted_at=now, updated_at=now)
    pipeline.deleted_at = now
    pipeline.updated_at = now
    _pushed(pipeline.company_id, pipeline.pk)


@transaction.atomic
def restore_pipeline(pipeline: Pipeline) -> None:
    """Staff-level: bring back the pipeline and the stages deleted together with it."""
    deleted_at = pipeline.deleted_at
    if deleted_at is None:
        return
    if Pipeline.objects.for_company(pipeline.company_id).filter(name=pipeline.name).exists():
        raise Conflict(DUPLICATE_NAME)
    now = timezone.now()
    Pipeline.all_objects.filter(pk=pipeline.pk).update(deleted_at=None, updated_at=now)
    pipeline.deleted_at = None
    pipeline.updated_at = now
    Stage.all_objects.filter(pipeline=pipeline, deleted_at=deleted_at).update(
        deleted_at=None, updated_at=now
    )
    _renumber(list(_alive_stages_of(pipeline)))
    _pushed(pipeline.company_id, pipeline.pk)


# ---------- stages ----------


def list_stages(actor: Membership, pipeline_id: int) -> QuerySet[Stage]:
    pipeline = _find_pipeline(actor, pipeline_id)
    return _alive_stages(actor, pipeline)


def get_stage(actor: Membership, pipeline_id: int, stage_id: int) -> Stage:
    pipeline = _find_pipeline(actor, pipeline_id)
    stage = get_for_tenant(Stage, actor, stage_id)
    if stage.pipeline_id != pipeline.pk:
        raise NotFound("Stage not found.")
    return stage


@transaction.atomic
def create_stage(
    *,
    actor: Membership,
    pipeline_id: int,
    name: str,
    probability: int = 100,
    rotting_days: int | None = None,
    position: int | None = None,
) -> Stage:
    _require_manager(actor)
    name = _clean_name(name, what="stage")
    _validate_probability(probability)
    _validate_rotting_days(rotting_days)
    pipeline = _lock_pipeline(actor, pipeline_id)
    stages = list(_alive_stages(actor, pipeline))
    index = len(stages) if position is None else max(0, min(position, len(stages)))
    stage = Stage.objects.create(
        company=actor.company,
        pipeline=pipeline,
        name=name,
        probability=probability,
        rotting_days=rotting_days,
        position=index,
    )
    # Make room: everything at or after the new index moves one slot down.
    _renumber([*stages[:index], stage, *stages[index:]])
    _pushed(pipeline.company_id, pipeline.pk)
    return stage


def update_stage(*, actor: Membership, pipeline_id: int, stage_id: int, **fields: Any) -> Stage:
    _require_manager(actor)
    unknown = sorted(set(fields) - STAGE_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only stage fields: {', '.join(unknown)}.")
    stage = get_stage(actor, pipeline_id, stage_id)
    if "name" in fields:
        fields["name"] = _clean_name(fields["name"], what="stage")
    if "probability" in fields:
        _validate_probability(fields["probability"])
    if "rotting_days" in fields:
        _validate_rotting_days(fields["rotting_days"])
    for key, value in fields.items():
        setattr(stage, key, value)
    stage.save(update_fields=[*fields, "updated_at"])
    _pushed(stage.company_id, stage.pipeline_id)
    return stage


@transaction.atomic
def delete_stage(
    *, actor: Membership, pipeline_id: int, stage_id: int, move_to_stage_id: int | None = None
) -> None:
    """Soft delete a stage; with `move_to_stage_id`, its deals (any status, deleted
    included) are moved there first."""
    _require_manager(actor)
    stage = get_stage(actor, pipeline_id, stage_id)
    if move_to_stage_id is not None:
        target = get_stage(actor, pipeline_id, move_to_stage_id)
        if target.pk == stage.pk:
            raise InvalidData(MOVE_TARGET_SAME)
        now = timezone.now()
        with pghistory.context(user=actor.user_id):
            Deal.all_objects.filter(stage_id=stage.pk).update(
                stage=target, stage_changed_at=now, updated_at=now
            )
    soft_delete_stage(stage)


@transaction.atomic
def soft_delete_stage(stage: Stage) -> None:
    """Staff-level: soft delete a stage and renumber the remaining ones."""
    pipeline = Pipeline.all_objects.select_for_update().get(pk=stage.pipeline_id)
    remaining = [s for s in _alive_stages_of(pipeline) if s.pk != stage.pk]
    if not remaining:
        raise Conflict(LAST_STAGE)
    # Any status counts: won/lost deals still point at their stage.
    if Deal.objects.filter(stage_id=stage.pk).exists():
        raise Conflict(STAGE_HAS_DEALS)
    stage.soft_delete()
    _renumber(remaining)
    _pushed(pipeline.company_id, pipeline.pk)


@transaction.atomic
def restore_stage(stage: Stage) -> None:
    """Staff-level: restore a stage at the end of its (alive) pipeline."""
    pipeline = Pipeline.all_objects.select_for_update().get(pk=stage.pipeline_id)
    if pipeline.is_deleted:
        raise Conflict("Restore the pipeline first.")
    count = _alive_stages_of(pipeline).count()
    stage.restore()
    Stage.all_objects.filter(pk=stage.pk).update(position=count)
    stage.position = count
    _pushed(pipeline.company_id, pipeline.pk)


@transaction.atomic
def reorder_stages(*, actor: Membership, pipeline_id: int, stage_ids: Sequence[int]) -> list[Stage]:
    _require_manager(actor)
    pipeline = _lock_pipeline(actor, pipeline_id)
    stages = {s.pk: s for s in _alive_stages(actor, pipeline)}
    if len(stage_ids) != len(set(stage_ids)) or set(stage_ids) != set(stages):
        raise InvalidData("stage_ids must list every stage of the pipeline exactly once.")
    ordered = [stages[pk] for pk in stage_ids]
    _renumber(ordered)
    _pushed(pipeline.company_id, pipeline.pk)
    return ordered
