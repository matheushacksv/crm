from typing import Any

from django.conf import settings
from django.db import models


def _count() -> Any:
    return models.PositiveIntegerField(default=0, editable=False)


def _when() -> Any:
    return models.DateTimeField(null=True, blank=True, editable=False)


def _user() -> Any:
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )


class DealCounters(models.Model):
    open_deals_count = _count()
    won_deals_count = _count()
    lost_deals_count = _count()
    closed_deals_count = _count()

    class Meta:
        abstract = True


class ActivityFields(models.Model):
    activities_count = _count()
    done_activities_count = _count()
    pending_activities_count = _count()
    email_messages_count = _count()
    next_activity_at = _when()
    last_activity_at = _when()
    last_email_received_at = _when()
    last_email_sent_at = _when()
    last_activity_updated_at = _when()
    last_activity_deleted_at = _when()
    last_activity_updated_by = _user()
    last_activity_deleted_by = _user()

    class Meta:
        abstract = True


class SystemFields(DealCounters, ActivityFields):
    # System fields maintained by deals/activities/e-mails (not built yet).
    class Meta:
        abstract = True
