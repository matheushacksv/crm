import importlib

import pytest
from django.apps import apps

from app.activities import services
from app.activities.models import Activity
from app.corporations.models import Corporation
from app.deals.models import Deal
from app.people.models import Person

pytestmark = pytest.mark.django_db

migration = importlib.import_module(
    "app.activities.migrations.0004_activities_follow_their_deal_links"
)


def test_stale_activities_take_their_deal_links(actor, deal, activity_type, person, corporation):
    a = services.create_activity(
        actor=actor,
        deal_id=deal.pk,
        type_id=activity_type.pk,
        subject="Call",
        due_date=deal.created_at.date(),
    )
    services.update_activity(actor=actor, activity_id=a.pk, done=True)
    # The deal moved to the corporation before the fix: activities kept the old links.
    Deal.objects.filter(pk=deal.pk).update(person=None, corporation=corporation)

    migration.follow_deal_links(apps, None)

    assert Activity.objects.values_list("person_id", "corporation_id").get() == (
        None,
        corporation.pk,
    )
    gone = Person.objects.get(pk=person.pk)
    got = Corporation.objects.get(pk=corporation.pk)
    assert (gone.activities_count, gone.last_activity_at) == (0, None)
    assert (got.activities_count, got.done_activities_count, got.pending_activities_count) == (
        1,
        1,
        0,
    )
    assert got.last_activity_at is not None
    assert got.next_activity_at is None


def test_pending_activity_and_matching_rows(actor, make_deal, activity_type, person, corporation):
    deal = make_deal(corporation_id=corporation.pk)
    services.create_activity(
        actor=actor,
        deal_id=deal.pk,
        type_id=activity_type.pk,
        subject="Call",
        due_date=deal.created_at.date(),
    )
    Deal.objects.filter(pk=deal.pk).update(person=person)
    untouched = make_deal(person_id=person.pk)
    services.create_activity(
        actor=actor,
        deal_id=untouched.pk,
        type_id=activity_type.pk,
        subject="Ok",
        due_date=deal.created_at.date(),
    )

    migration.follow_deal_links(apps, None)

    assert set(Activity.objects.values_list("person_id", "corporation_id")) == {
        (person.pk, corporation.pk),
        (person.pk, None),
    }
    fresh = Person.objects.get(pk=person.pk)
    assert (fresh.activities_count, fresh.pending_activities_count) == (2, 2)
    assert fresh.next_activity_at is not None
