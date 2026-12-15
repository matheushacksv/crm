from uuid import UUID

from django.db.models.functions import Lower
from ninja import Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.listing import listing
from api.pagination import paginated
from app.companies import services as companies
from app.pipelines import services
from app.pipelines.schemas import (
    PipelineIn,
    PipelineOut,
    PipelinePatch,
    StageIn,
    StageOrderIn,
    StageOut,
    StagePatch,
)


@api_controller("/companies", tags=["pipelines"], permissions=[IsAuthenticated])
class PipelineController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    # ---------- Pipelines ----------

    @route.get(
        "/{company_id}/pipelines",
        response=PaginatedResponseSchema[PipelineOut],
        url_name="pipeline-list",
    )
    @listing(
        search_fields=["name"],
        ordering_fields={"name": Lower("name"), "created_at": "created_at"},
        default_ordering="name",
    )
    def list_pipelines(self, company_id: UUID):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_pipelines(actor)

    @route.post("/{company_id}/pipelines", response={201: PipelineOut}, url_name="pipeline-create")
    def create_pipeline(self, company_id: UUID, payload: PipelineIn):
        actor = companies.get_membership(self.current_user, company_id)
        pipeline = services.create_pipeline(actor=actor, name=payload.name, stages=payload.stages)
        return Status(201, services.get_pipeline(actor, pipeline.pk))

    @route.get(
        "/{company_id}/pipelines/{pipeline_id}", response=PipelineOut, url_name="pipeline-detail"
    )
    def get_pipeline(self, company_id: UUID, pipeline_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_pipeline(actor, pipeline_id)

    @route.patch(
        "/{company_id}/pipelines/{pipeline_id}", response=PipelineOut, url_name="pipeline-update"
    )
    def update_pipeline(self, company_id: UUID, pipeline_id: int, payload: PipelinePatch):
        actor = companies.get_membership(self.current_user, company_id)
        services.update_pipeline(actor=actor, pipeline_id=pipeline_id, name=payload.name)
        return services.get_pipeline(actor, pipeline_id)

    @route.post(
        "/{company_id}/pipelines/{pipeline_id}/duplicate",
        response={201: PipelineOut},
        url_name="pipeline-duplicate",
    )
    def duplicate_pipeline(self, company_id: UUID, pipeline_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        pipeline = services.duplicate_pipeline(actor=actor, pipeline_id=pipeline_id)
        return Status(201, services.get_pipeline(actor, pipeline.pk))

    @route.delete(
        "/{company_id}/pipelines/{pipeline_id}", response={204: None}, url_name="pipeline-delete"
    )
    def delete_pipeline(self, company_id: UUID, pipeline_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_pipeline(actor=actor, pipeline_id=pipeline_id)
        return Status(204, None)

    # ---------- Stages ----------

    @route.get(
        "/{company_id}/pipelines/{pipeline_id}/stages",
        response=PaginatedResponseSchema[StageOut],
        url_name="stage-list",
    )
    @paginated()
    def list_stages(self, company_id: UUID, pipeline_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_stages(actor, pipeline_id)

    @route.post(
        "/{company_id}/pipelines/{pipeline_id}/stages",
        response={201: StageOut},
        url_name="stage-create",
    )
    def create_stage(self, company_id: UUID, pipeline_id: int, payload: StageIn):
        actor = companies.get_membership(self.current_user, company_id)
        stage = services.create_stage(actor=actor, pipeline_id=pipeline_id, **payload.dict())
        return Status(201, stage)

    # Declared before `stages/{stage_id}` so "order" can never be read as an id.
    @route.put(
        "/{company_id}/pipelines/{pipeline_id}/stages/order",
        response=list[StageOut],
        url_name="stage-reorder",
    )
    def reorder_stages(self, company_id: UUID, pipeline_id: int, payload: StageOrderIn):
        actor = companies.get_membership(self.current_user, company_id)
        return services.reorder_stages(
            actor=actor, pipeline_id=pipeline_id, stage_ids=payload.stage_ids
        )

    @route.get(
        "/{company_id}/pipelines/{pipeline_id}/stages/{stage_id}",
        response=StageOut,
        url_name="stage-detail",
    )
    def get_stage(self, company_id: UUID, pipeline_id: int, stage_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_stage(actor, pipeline_id, stage_id)

    @route.patch(
        "/{company_id}/pipelines/{pipeline_id}/stages/{stage_id}",
        response=StageOut,
        url_name="stage-update",
    )
    def update_stage(self, company_id: UUID, pipeline_id: int, stage_id: int, payload: StagePatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_stage(
            actor=actor,
            pipeline_id=pipeline_id,
            stage_id=stage_id,
            **payload.dict(exclude_unset=True),
        )

    @route.delete(
        "/{company_id}/pipelines/{pipeline_id}/stages/{stage_id}",
        response={204: None},
        url_name="stage-delete",
    )
    def delete_stage(
        self, company_id: UUID, pipeline_id: int, stage_id: int, move_to_stage_id: int | None = None
    ):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_stage(
            actor=actor,
            pipeline_id=pipeline_id,
            stage_id=stage_id,
            move_to_stage_id=move_to_stage_id,
        )
        return Status(204, None)
