import pytest

from app.activities import services
from app.corporations import services as corp_services
from app.deals import services as deal_services
from app.people import services as people_services
from app.pipelines import services as pipeline_services


@pytest.fixture
def actor(team):
    return team["owner"]


@pytest.fixture
def activity_type(actor):
    return services.create_activity_type(actor=actor, name="Call", icon="phone")


@pytest.fixture
def person(actor):
    return people_services.create_person(actor=actor, name="Ann")


@pytest.fixture
def corporation(actor):
    return corp_services.create_corporation(actor=actor, name="Acme SA")


@pytest.fixture
def make_deal(actor):
    pipeline = pipeline_services.create_pipeline(actor=actor, name="Sales", stages=["New"])

    def make(**links):
        return deal_services.create_deal(
            actor=actor,
            name="d",
            pipeline_id=pipeline.pk,
            stage_id=pipeline.stages.get().pk,
            **links,
        )

    return make


@pytest.fixture
def deal(make_deal, person):
    return make_deal(person_id=person.pk)
