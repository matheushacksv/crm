from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from app.common.metrics import ActivityFields, DealCounters, SystemFields
from app.corporations.models import Corporation
from app.deals.models import Currency, Deal, DealStatus
from app.people.models import Person
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def pipeline(company):
    return pipeline_services.create_default_pipeline(company)


@pytest.fixture
def person(company):
    return Person.objects.create(company=company, name="Ann")


def make_deal(company, pipeline, **kw) -> Deal:
    return Deal.objects.create(
        company=company, name="D", pipeline=pipeline, stage=pipeline.stages.first(), **kw
    )


def test_defaults_and_str(company, pipeline, person):
    d = make_deal(company, pipeline, person=person)
    assert str(d) == "D"
    assert (d.value, d.currency, d.status) == (Decimal("0"), Currency.BRL, DealStatus.OPEN)
    assert (d.won_at, d.lost_at, d.closed_at, d.stage_changed_at) == (None,) * 4
    assert d.activities_count == 0


def test_metrics_split():
    assert issubclass(SystemFields, DealCounters)
    assert issubclass(SystemFields, ActivityFields)
    assert not issubclass(Deal, DealCounters)
    assert issubclass(Deal, ActivityFields)


def test_needs_person_or_corporation(company, pipeline, person):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_deal(company, pipeline)
    corp = Corporation.objects.create(company=company, name="Acme")
    make_deal(company, pipeline, corporation=corp)
    with pytest.raises(ValidationError, match="needs a person or a corporation"):
        Deal(
            company=company, name="x", pipeline=pipeline, stage=pipeline.stages.first()
        ).full_clean(exclude=["pipeline", "stage"])


def test_protect(company, pipeline, person):
    d = make_deal(company, pipeline, person=person)
    for target in (person, d.stage, pipeline):
        with pytest.raises(ProtectedError):
            target.delete()


def test_ordering_newest_first(company, pipeline, person):
    a = make_deal(company, pipeline, person=person)
    b = make_deal(company, pipeline, person=person)
    assert list(Deal.objects.all()) == [b, a]
