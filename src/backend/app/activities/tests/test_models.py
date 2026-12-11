import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from app.activities.models import Activity, ActivityType
from app.companies.models import Company

pytestmark = pytest.mark.django_db


def make_activity(company, deal, atype, **kw) -> Activity:
    kw.setdefault("subject", "Call Ann")
    kw.setdefault("due_date", "2026-01-10")
    return Activity.objects.create(company=company, type=atype, deal=deal, **kw)


def test_str_and_defaults(company, deal, activity_type):
    assert str(activity_type) == "Call"
    a = make_activity(company, deal, activity_type)
    assert str(a) == "Call Ann"
    assert (a.priority, a.done, a.done_at, a.due_time, a.reminder_minutes) == (
        "",
        False,
        None,
        None,
        None,
    )


def test_type_ordering_and_unique_name(company, activity_type):
    ActivityType.objects.create(company=company, name="A", icon="flag", position=0)
    ActivityType.objects.filter(pk=activity_type.pk).update(position=1)
    assert [t.name for t in ActivityType.objects.all()] == ["A", "Call"]
    with pytest.raises(IntegrityError), transaction.atomic():
        ActivityType.objects.create(company=company, name="CALL", icon="flag")
    other = Company.objects.create(name="Other")
    ActivityType.objects.create(company=other, name="Call", icon="phone")  # per company
    activity_type.soft_delete()
    ActivityType.objects.create(company=company, name="Call", icon="phone")  # alive only


def test_activity_ordering(company, deal, activity_type):
    late = make_activity(company, deal, activity_type, due_date="2026-01-12")
    timed = make_activity(company, deal, activity_type, due_time="09:00")
    allday = make_activity(company, deal, activity_type)
    done = make_activity(company, deal, activity_type, due_date="2026-01-01", done=True)
    assert list(Activity.objects.all()) == [allday, timed, late, done]


def test_tenant_checks(company, deal, activity_type):
    other = Company.objects.create(name="Other")
    foreign_type = ActivityType.objects.create(company=other, name="X", icon="flag")
    with pytest.raises(ValidationError, match="different company"):
        make_activity(company, deal, foreign_type)
    with pytest.raises(ValidationError, match="different company"):
        make_activity(other, deal, activity_type)


def test_protect(company, deal, activity_type, person):
    make_activity(company, deal, activity_type, person=person)
    for obj in (activity_type, deal, person):
        with pytest.raises(ProtectedError):
            obj.delete()
