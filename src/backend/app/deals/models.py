from decimal import Decimal
from typing import Any

import pghistory
from django.db import models

from app.common.metrics import ActivityFields
from app.companies.tenancy import TenantModel


class Currency(models.TextChoices):
    BRL = "BRL", "Brazilian real"


class DealStatus(models.TextChoices):
    OPEN = "open", "Open"
    WON = "won", "Won"
    LOST = "lost", "Lost"


def _system_when() -> Any:
    return models.DateTimeField(null=True, blank=True, editable=False)


# Every stage a deal enters (on create and on each move), with who moved it in the event's
# context ("user"): the deal page shows the time spent in each stage from it.
@pghistory.track(
    pghistory.InsertEvent("created"),
    pghistory.UpdateEvent("moved"),
    fields=["pipeline", "stage"],
    model_name="DealStageEvent",
    obj_field=pghistory.ObjForeignKey(related_name="stage_events"),
)
class Deal(TenantModel, ActivityFields):
    # Activity metrics come from `ActivityFields`; maintained once activities/e-mails exist.
    name = models.CharField(max_length=255)
    value = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal("0"))
    currency = models.CharField(max_length=3, choices=Currency, default=Currency.BRL)
    pipeline = models.ForeignKey(
        "pipelines.Pipeline", on_delete=models.PROTECT, related_name="deals"
    )
    stage = models.ForeignKey("pipelines.Stage", on_delete=models.PROTECT, related_name="deals")
    status = models.CharField(max_length=4, choices=DealStatus, default=DealStatus.OPEN)
    lost_reason = models.CharField(max_length=255, blank=True)  # free text; a list comes later
    # What the user typed when the reason is "Outro" (sentence case, see services._sentence).
    lost_reason_detail = models.CharField(max_length=255, blank=True)
    lost_note = models.TextField(blank=True)
    won_at = _system_when()
    lost_at = _system_when()
    closed_at = _system_when()
    stage_changed_at = _system_when()
    person = models.ForeignKey(
        "people.Person", null=True, blank=True, on_delete=models.PROTECT, related_name="deals"
    )
    corporation = models.ForeignKey(
        "corporations.Corporation",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deals",
    )
    tags = models.ManyToManyField("tags.Tag", blank=True, related_name="deals")
    custom_fields = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(person__isnull=False) | models.Q(corporation__isnull=False),
                name="deal_has_person_or_corporation",
                violation_error_message="A deal needs a person or a corporation.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class LostReason(TenantModel):
    """A reason a company picks when it marks a deal as lost (configurable per company)."""

    name = models.CharField(max_length=255)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self) -> str:
        return self.name
