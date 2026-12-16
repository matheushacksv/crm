from uuid import UUID

from django.db.models.functions import Lower
from ninja import Query, Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema
from pydantic import Json

from api.endpoints.base import BaseController
from api.listing import apply_search, listing
from app.companies import services as companies
from app.deals import services
from app.deals.schemas import (
    DealBulkDeleteIn,
    DealBulkOut,
    DealBulkUpdateIn,
    DealConditions,
    DealFilter,
    DealIn,
    DealOut,
    DealPatch,
    DealSelection,
    StageEntryOut,
    StageSummaryOut,
)

DEAL_SEARCH_FIELDS = ["name", "person__name", "corporation__name"]


def _selected(actor, selection: DealSelection):
    deals = services.select_deals(
        actor,
        ids=selection.ids,
        pipeline_id=selection.pipeline_id,
        conditions=selection.conditions.model_dump() if selection.conditions else None,
        exclude_ids=selection.exclude_ids,
    )
    return apply_search(deals, DEAL_SEARCH_FIELDS, selection.search)


@api_controller("/companies", tags=["deals"], permissions=[IsAuthenticated])
class DealController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/deals",
        response=PaginatedResponseSchema[DealOut],
        url_name="deal-list",
    )
    @listing(
        search_fields=DEAL_SEARCH_FIELDS,
        ordering_fields={
            "name": Lower("name"),
            "value": "value",
            "created_at": "created_at",
            "updated_at": "updated_at",
            "stage_changed_at": "stage_changed_at",
            "closed_at": "closed_at",
            "next_activity_at": "next_activity_at",
        },
        default_ordering="-created_at",
    )
    def list_deals(
        self,
        company_id: UUID,
        filters: Query[DealFilter],
        conditions: Json[DealConditions] | None = None,
    ):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_deals(
            actor,
            filters=filters.get_filter_expression(),
            conditions=conditions.model_dump() if conditions else None,
        )

    @route.get(
        "/{company_id}/deals/summary",
        response=list[StageSummaryOut],
        url_name="deal-summary",
    )
    def summarize_deals(
        self,
        company_id: UUID,
        filters: Query[DealFilter],
        conditions: Json[DealConditions] | None = None,
    ):
        actor = companies.get_membership(self.current_user, company_id)
        return services.summarize_deals(
            actor,
            filters=filters.get_filter_expression(),
            conditions=conditions.model_dump() if conditions else None,
        )

    @route.post(
        "/{company_id}/deals/bulk-update", response=DealBulkOut, url_name="deal-bulk-update"
    )
    def bulk_update_deals(self, company_id: UUID, payload: DealBulkUpdateIn):
        actor = companies.get_membership(self.current_user, company_id)
        changes = payload.changes.dict(exclude_unset=True)
        deals = _selected(actor, payload.selection)
        return {"count": services.bulk_update_deals(actor=actor, deals=deals, changes=changes)}

    @route.post(
        "/{company_id}/deals/bulk-delete", response=DealBulkOut, url_name="deal-bulk-delete"
    )
    def bulk_delete_deals(self, company_id: UUID, payload: DealBulkDeleteIn):
        actor = companies.get_membership(self.current_user, company_id)
        deals = _selected(actor, payload.selection)
        return {"count": services.bulk_delete_deals(actor=actor, deals=deals)}

    @route.post("/{company_id}/deals", response={201: DealOut}, url_name="deal-create")
    def create_deal(self, company_id: UUID, payload: DealIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_deal(actor=actor, **payload.dict()))

    @route.get("/{company_id}/deals/{deal_id}", response=DealOut, url_name="deal-detail")
    def get_deal(self, company_id: UUID, deal_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_deal(actor, deal_id)

    @route.get(
        "/{company_id}/deals/{deal_id}/stage-history",
        response=list[StageEntryOut],
        url_name="deal-stage-history",
    )
    def stage_history(self, company_id: UUID, deal_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.stage_history(actor, deal_id)

    @route.patch("/{company_id}/deals/{deal_id}", response=DealOut, url_name="deal-update")
    def update_deal(self, company_id: UUID, deal_id: int, payload: DealPatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_deal(
            actor=actor, deal_id=deal_id, **payload.dict(exclude_unset=True)
        )

    @route.delete("/{company_id}/deals/{deal_id}", response={204: None}, url_name="deal-delete")
    def delete_deal(self, company_id: UUID, deal_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_deal(actor=actor, deal_id=deal_id)
        return Status(204, None)
