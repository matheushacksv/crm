"""Stages and pipelines that still have deals can't be deleted."""

import pytest

from app.common.exceptions import Conflict
from app.deals import services as deal_services
from app.deals.models import DealStatus
from app.people import services as people_services
from app.pipelines import services
from app.pipelines.models import Pipeline, Stage

pytestmark = pytest.mark.django_db


@pytest.fixture
def pipeline(team) -> Pipeline:
    return services.create_pipeline(actor=team["owner"], name="Sales", stages=["Lead", "Won"])


@pytest.fixture
def lead(pipeline) -> Stage:
    return pipeline.stages.get(position=0)


@pytest.fixture
def make_deal(team, pipeline, lead):
    person = people_services.create_person(actor=team["owner"], name="Ann")

    def _make(status: str = DealStatus.OPEN):
        deal = deal_services.create_deal(
            actor=team["owner"],
            name="Big deal",
            pipeline_id=pipeline.pk,
            stage_id=lead.pk,
            person_id=person.pk,
        )
        if status != DealStatus.OPEN:
            deal_services.update_deal(actor=team["owner"], deal_id=deal.pk, status=status)
        return deal

    return _make


class TestDeleteStage:
    @pytest.mark.parametrize("status", [DealStatus.OPEN, DealStatus.WON, DealStatus.LOST])
    def test_refused_while_it_has_deals(self, team, pipeline, lead, make_deal, status):
        make_deal(status)
        with pytest.raises(Conflict, match="stage has deals"):
            services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=lead.pk)
        assert Stage.objects.filter(pk=lead.pk).exists()

    def test_deleted_deals_dont_count(self, team, pipeline, lead, make_deal):
        deal = make_deal()
        deal_services.delete_deal(actor=team["owner"], deal_id=deal.pk)
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=lead.pk)
        assert not Stage.objects.filter(pk=lead.pk).exists()

    def test_other_stages_are_unaffected(self, team, pipeline, make_deal):
        make_deal()
        won = pipeline.stages.get(position=1)
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=won.pk)
        assert not Stage.objects.filter(pk=won.pk).exists()


class TestDeletePipeline:
    @pytest.mark.parametrize("status", [DealStatus.OPEN, DealStatus.WON, DealStatus.LOST])
    def test_refused_while_it_has_deals(self, team, pipeline, make_deal, status):
        make_deal(status)
        with pytest.raises(Conflict, match="pipeline has deals"):
            services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        pipeline.refresh_from_db()
        assert not pipeline.is_deleted
        assert pipeline.stages.count() == 2

    def test_deleted_deals_dont_count(self, team, pipeline, make_deal):
        deal = make_deal()
        deal_services.delete_deal(actor=team["owner"], deal_id=deal.pk)
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        assert not Pipeline.objects.filter(pk=pipeline.pk).exists()
