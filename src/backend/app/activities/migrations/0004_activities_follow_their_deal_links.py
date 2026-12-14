from datetime import datetime, time

from django.db import migrations
from django.db.models import Count, F, Q
from django.utils import timezone


# Frozen copy of the services' counter logic at the time of writing: migrations must
# not import app code that can change later.
def _due_moment(due_date, due_time):
    naive = datetime.combine(due_date, due_time or time.min)
    return timezone.make_aware(naive, timezone.get_default_timezone())


def _refresh(model, Activity, field, pk):
    mine = Activity.objects.filter(**{field: pk}, deleted_at__isnull=True)
    totals = mine.aggregate(total=Count("pk"), done=Count("pk", filter=Q(done=True)))
    next_up = (
        mine.filter(done=False)
        .order_by("due_date", F("due_time").asc(nulls_first=True))
        .values_list("due_date", "due_time")
        .first()
    )
    last_done = (
        mine.filter(done=True)
        .order_by("-due_date", F("due_time").desc(nulls_last=True))
        .values_list("due_date", "due_time")
        .first()
    )
    model.objects.filter(pk=pk).update(
        activities_count=totals["total"],
        done_activities_count=totals["done"],
        pending_activities_count=totals["total"] - totals["done"],
        next_activity_at=_due_moment(*next_up) if next_up else None,
        last_activity_at=_due_moment(*last_done) if last_done else None,
    )


def follow_deal_links(apps, schema_editor):
    """Activities whose person/corporation no longer match their deal's (the deal's
    links changed after they were created) take the deal's, and the counters of every
    person/corporation involved are recomputed."""
    Activity = apps.get_model("activities", "Activity")
    Person = apps.get_model("people", "Person")
    Corporation = apps.get_model("corporations", "Corporation")
    people, corporations = set(), set()
    # Compared in Python: SQL `=` never matches two NULLs. Historical managers include
    # soft-deleted rows, so deleted activities follow too (for a later restore).
    rows = Activity.objects.values_list(
        "pk", "person_id", "corporation_id", "deal__person_id", "deal__corporation_id"
    )
    for pk, person, corporation, deal_person, deal_corporation in rows:
        if (person, corporation) == (deal_person, deal_corporation):
            continue
        people |= {person, deal_person}
        corporations |= {corporation, deal_corporation}
        Activity.objects.filter(pk=pk).update(
            person_id=deal_person, corporation_id=deal_corporation
        )
    for model, field, ids in (
        (Person, "person_id", people),
        (Corporation, "corporation_id", corporations),
    ):
        for pk in ids - {None}:
            _refresh(model, Activity, field, pk)


class Migration(migrations.Migration):
    dependencies = [
        ("activities", "0003_activity_remind_at_activity_activity_owner_remind_at"),
        ("corporations", "0001_initial"),
        ("deals", "0001_initial"),
        ("people", "0002_person_corporation"),
    ]

    operations = [migrations.RunPython(follow_deal_links, migrations.RunPython.noop)]
