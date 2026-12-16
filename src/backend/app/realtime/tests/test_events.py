"""The services that change what a funnel shows push an event after committing."""

from datetime import date
from decimal import Decimal

import pytest

from app.activities import services as activity_services
from app.corporations import services as corp_services
from app.deals import services as deal_services
from app.pipelines import services as pipeline_services
from app.realtime import services as realtime

pytestmark = pytest.mark.django_db


@pytest.fixture
def pushed(monkeypatch, django_capture_on_commit_callbacks):
    """Run `action()` and return the events it pushed (after its on_commit callbacks)."""
    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        realtime, "_send", lambda company_id, payload: sent.append((str(company_id), payload))
    )

    def _run(action):
        sent.clear()
        with django_capture_on_commit_callbacks(execute=True):
            action()
        return list(sent)

    return _run


@pytest.fixture
def owner(team):
    return team["owner"]


@pytest.fixture
def pipeline(owner):
    return pipeline_services.create_pipeline(actor=owner, name="Sales", stages=["New", "Won"])


@pytest.fixture
def deal(owner, pipeline):
    corporation = corp_services.create_corporation(actor=owner, name="Acme SA")
    return deal_services.create_deal(
        actor=owner,
        name="Big",
        pipeline_id=pipeline.pk,
        stage_id=pipeline.stages.first().pk,
        corporation_id=corporation.pk,
    )


def test_pipeline_writes_push_a_pipeline_event(pushed, owner, pipeline):
    company = str(owner.company_id)
    event = [(company, {"kind": "pipeline", "pipeline_id": pipeline.pk})]
    first, second = pipeline.stages.all()
    kw = {"actor": owner, "pipeline_id": pipeline.pk}

    assert pushed(lambda: pipeline_services.update_pipeline(**kw, name="Vendas")) == event
    assert (
        pushed(lambda: pipeline_services.update_stage(**kw, stage_id=first.pk, name="X")) == event
    )
    assert (
        pushed(lambda: pipeline_services.reorder_stages(**kw, stage_ids=[second.pk, first.pk]))
        == event
    )
    assert pushed(lambda: pipeline_services.create_stage(**kw, name="Lost")) == event
    assert pushed(lambda: pipeline_services.delete_stage(**kw, stage_id=first.pk)) == event
    assert pushed(lambda: pipeline_services.restore_stage(first)) == event

    copy = pushed(lambda: pipeline_services.duplicate_pipeline(**kw))
    assert copy[0][1]["kind"] == "pipeline"
    assert copy[0][1]["pipeline_id"] != pipeline.pk
    assert pushed(lambda: pipeline_services.delete_pipeline(**kw)) == event
    pipeline.refresh_from_db()
    assert pushed(lambda: pipeline_services.restore_pipeline(pipeline)) == event


def test_create_pipeline_pushes_once(pushed, owner):
    events = pushed(lambda: pipeline_services.create_pipeline(actor=owner, name="B", stages=["a"]))
    assert [payload["kind"] for _, payload in events] == ["pipeline"]


def test_deal_writes_push_a_deal_event(pushed, owner, deal):
    event = [(str(owner.company_id), {"kind": "deal", "deal_id": deal.pk})]

    assert (
        pushed(lambda: deal_services.update_deal(actor=owner, deal_id=deal.pk, name="Bigger"))
        == event
    )
    assert pushed(lambda: deal_services.delete_deal(actor=owner, deal_id=deal.pk)) == event
    assert pushed(lambda: deal_services.restore_deal(deal)) == event


def test_create_deal_pushes_a_deal_event(pushed, owner, pipeline):
    events = pushed(
        lambda: deal_services.create_deal(
            actor=owner,
            name="New",
            pipeline_id=pipeline.pk,
            stage_id=pipeline.stages.first().pk,
            corporation_id=corp_services.create_corporation(actor=owner, name="C").pk,
        )
    )
    assert [payload["kind"] for _, payload in events] == ["deal"]


def test_activity_writes_push_their_deal(pushed, owner, deal):
    kind = activity_services.create_activity_type(actor=owner, name="Call", icon="phone")
    event = (str(owner.company_id), {"kind": "deal", "deal_id": deal.pk})

    def create():
        return activity_services.create_activity(
            actor=owner, deal_id=deal.pk, type_id=kind.pk, subject="Ring", due_date=date.today()
        )

    assert event in pushed(create)
    activity = activity_services.list_activities(owner).get()
    assert event in pushed(
        lambda: activity_services.update_activity(actor=owner, activity_id=activity.pk, done=True)
    )
    assert event in pushed(
        lambda: activity_services.delete_activity(actor=owner, activity_id=activity.pk)
    )


def test_bulk_update_pushes_one_deal_event_per_deal(pushed, owner, pipeline, deal):
    second = deal_services.create_deal(
        actor=owner,
        name="Wagner Vinicius",
        pipeline_id=pipeline.pk,
        stage_id=pipeline.stages.first().pk,
        person_id=deal.person_id,
        corporation_id=deal.corporation_id,
    )
    deals = deal_services.select_deals(owner, ids=[deal.pk, second.pk])
    events = pushed(
        lambda: deal_services.bulk_update_deals(
            actor=owner, deals=deals, changes={"value": Decimal("3")}
        )
    )
    company = str(owner.company_id)
    assert sorted(events, key=lambda e: e[1]["deal_id"]) == [
        (company, {"kind": "deal", "deal_id": pk}) for pk in sorted([deal.pk, second.pk])
    ]
