from datetime import time
from uuid import UUID

from django.db.models import DateTimeField, ExpressionWrapper, F, Value
from django.db.models.functions import Coalesce, Lower
from ninja import Query, Status
from ninja_extra import api_controller, route
from ninja_extra.permissions import IsAuthenticated
from ninja_extra.schemas import PaginatedResponseSchema

from api.endpoints.base import BaseController
from api.listing import listing
from app.activities import services
from app.activities.schemas import (
    ActivityFilter,
    ActivityIn,
    ActivityOut,
    ActivityPatch,
    ReminderSnoozeIn,
)
from app.companies import services as companies

# due_date + due_time as one timestamp; an all-day activity (null time) counts as 00:00.
DUE = ExpressionWrapper(
    F("due_date") + Coalesce(F("due_time"), Value(time.min)),
    output_field=DateTimeField(),
)


@api_controller("/companies", tags=["activities"], permissions=[IsAuthenticated])
class ActivityController(BaseController):
    """HTTP only: parse input, call a service, shape output. Rules live in services."""

    @route.get(
        "/{company_id}/activities",
        response=PaginatedResponseSchema[ActivityOut],
        url_name="activity-list",
    )
    @listing(
        search_fields=["subject", "note"],
        ordering_fields={
            "due": DUE,
            "created_at": "created_at",
            "remind_at": "remind_at",
            "subject": Lower("subject"),
        },
        default_ordering="due",
    )
    def list_activities(self, company_id: UUID, filters: Query[ActivityFilter]):
        actor = companies.get_membership(self.current_user, company_id)
        return services.list_activities(actor, filters=filters.get_filter_expression())

    @route.post("/{company_id}/activities", response={201: ActivityOut}, url_name="activity-create")
    def create_activity(self, company_id: UUID, payload: ActivityIn):
        actor = companies.get_membership(self.current_user, company_id)
        return Status(201, services.create_activity(actor=actor, **payload.dict()))

    @route.get(
        "/{company_id}/activities/{activity_id}", response=ActivityOut, url_name="activity-detail"
    )
    def get_activity(self, company_id: UUID, activity_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.get_activity(actor, activity_id)

    @route.patch(
        "/{company_id}/activities/{activity_id}", response=ActivityOut, url_name="activity-update"
    )
    def update_activity(self, company_id: UUID, activity_id: int, payload: ActivityPatch):
        actor = companies.get_membership(self.current_user, company_id)
        return services.update_activity(
            actor=actor, activity_id=activity_id, **payload.dict(exclude_unset=True)
        )

    @route.delete(
        "/{company_id}/activities/{activity_id}", response={204: None}, url_name="activity-delete"
    )
    def delete_activity(self, company_id: UUID, activity_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        services.delete_activity(actor=actor, activity_id=activity_id)
        return Status(204, None)

    @route.post(
        "/{company_id}/activities/{activity_id}/snooze",
        response=ActivityOut,
        url_name="activities-snooze",
    )
    def snooze_reminder(self, company_id: UUID, activity_id: int, payload: ReminderSnoozeIn):
        actor = companies.get_membership(self.current_user, company_id)
        return services.snooze_reminder(
            actor=actor, activity_id=activity_id, minutes=payload.minutes
        )

    @route.post(
        "/{company_id}/activities/{activity_id}/dismiss",
        response=ActivityOut,
        url_name="activities-dismiss",
    )
    def dismiss_reminder(self, company_id: UUID, activity_id: int):
        actor = companies.get_membership(self.current_user, company_id)
        return services.dismiss_reminder(actor=actor, activity_id=activity_id)
