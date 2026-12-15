"""Stages and pipelines that still have deals can't be deleted."""

import pytest

from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Membership, Role
from app.deals import services as deal_services
from app.deals.models import Deal, DealStatus
from app.people import services as people_services
from app.pipelines import services
from app.pipelines.models import Pipeline, Stage

pytestmark = pytest.mark.django_db


@pytest.fixture
def spare(team):
    """A second pipeline, so tests can delete `pipeline` (the last one can't go)."""
    return services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])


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
    def test_refused_while_it_has_deals(self, team, pipeline, lead, make_deal, status, spare):
        make_deal(status)
        with pytest.raises(Conflict, match="stage has deals"):
            services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=lead.pk)
        assert Stage.objects.filter(pk=lead.pk).exists()

    def test_deleted_deals_dont_count(self, team, pipeline, lead, make_deal, spare):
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
    def test_refused_while_it_has_deals(self, team, pipeline, make_deal, status, spare):
        make_deal(status)
        with pytest.raises(Conflict, match="pipeline has deals"):
            services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        pipeline.refresh_from_db()
        assert not pipeline.is_deleted
        assert pipeline.stages.count() == 2

    def test_deleted_deals_dont_count(self, team, pipeline, make_deal, spare):
        deal = make_deal()
        deal_services.delete_deal(actor=team["owner"], deal_id=deal.pk)
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        assert not Pipeline.objects.filter(pk=pipeline.pk).exists()


class TestDeleteStageMovingDeals:
    @pytest.fixture
    def won(self, pipeline) -> Stage:
        return pipeline.stages.get(position=1)

    def delete(self, team, pipeline, stage, move_to, role="owner"):
        services.delete_stage(
            actor=team[role], pipeline_id=pipeline.pk, stage_id=stage.pk, move_to_stage_id=move_to
        )

    def test_moves_deals_of_any_status_and_records_history(
        self, team, pipeline, lead, won, make_deal
    ):
        deals = [make_deal(s) for s in (DealStatus.OPEN, DealStatus.WON, DealStatus.LOST)]
        gone = make_deal()
        deal_services.delete_deal(actor=team["owner"], deal_id=gone.pk)
        deals.append(gone)

        self.delete(team, pipeline, lead, won.pk)

        assert not Stage.objects.filter(pk=lead.pk).exists()
        for deal in deals:
            moved = Deal.all_objects.get(pk=deal.pk)
            assert moved.stage_id == won.pk
            assert moved.stage_changed_at > deal.stage_changed_at
            assert moved.stage_events.filter(stage_id=won.pk).exists()
        assert [e.stage_id for e in deal_services.stage_history(team["owner"], deals[0].pk)] == [
            lead.pk,
            won.pk,
        ]

    def test_target_is_optional_when_there_are_no_deals(self, team, pipeline, lead, won):
        self.delete(team, pipeline, lead, won.pk)
        assert not Stage.objects.filter(pk=lead.pk).exists()

    def test_same_stage_is_invalid(self, team, pipeline, lead, make_deal):
        make_deal()
        with pytest.raises(InvalidData, match="different stage"):
            self.delete(team, pipeline, lead, lead.pk)
        assert Stage.objects.filter(pk=lead.pk).exists()

    def test_stage_of_another_pipeline_is_not_found(self, team, pipeline, lead, make_deal):
        make_deal()
        other = services.create_pipeline(actor=team["owner"], name="Other", stages=["X"])
        with pytest.raises(NotFound):
            self.delete(team, pipeline, lead, other.stages.get().pk)
        assert Deal.objects.get().stage_id == lead.pk

    def test_deleted_target_is_not_found(self, team, pipeline, lead, won, make_deal):
        make_deal()
        services.create_stage(actor=team["owner"], pipeline_id=pipeline.pk, name="Extra")
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=won.pk)
        with pytest.raises(NotFound):
            self.delete(team, pipeline, lead, won.pk)

    def test_other_tenant_target_is_not_found(self, team, pipeline, lead, make_deal, make_user):
        make_deal()
        globex = Company.objects.create(name="Globex")
        foreign = services.create_pipeline(
            actor=Membership.objects.create(
                user=make_user("g@example.com"), company=globex, role=Role.OWNER
            ),
            name="Secret",
            stages=["A"],
        )
        with pytest.raises(NotFound):
            self.delete(team, pipeline, lead, foreign.stages.get().pk)

    def test_member_is_forbidden(self, team, pipeline, lead, won, make_deal):
        make_deal()
        with pytest.raises(NotAllowed):
            self.delete(team, pipeline, lead, won.pk, role="member")
        assert Deal.objects.get().stage_id == lead.pk

    def test_last_stage_rule_still_applies_and_rolls_back(self, team, make_user):
        single = services.create_pipeline(actor=team["owner"], name="One", stages=["Only"])
        only = single.stages.get()
        person = people_services.create_person(actor=team["owner"], name="Ann")
        deal_services.create_deal(
            actor=team["owner"],
            name="D",
            pipeline_id=single.pk,
            stage_id=only.pk,
            person_id=person.pk,
        )
        with pytest.raises(InvalidData):
            self.delete(team, single, only, only.pk)
        with pytest.raises(Conflict, match="at least one stage"):
            services.delete_stage(actor=team["owner"], pipeline_id=single.pk, stage_id=only.pk)


class TestLastPipeline:
    def test_only_pipeline_cannot_be_deleted(self, team, pipeline):
        with pytest.raises(Conflict, match="at least one pipeline"):
            services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        assert Pipeline.objects.filter(pk=pipeline.pk).exists()

    def test_other_companys_pipeline_does_not_count(self, team, pipeline):
        globex = Company.objects.create(name="Globex")
        services.create_default_pipeline(globex)
        with pytest.raises(Conflict, match="at least one pipeline"):
            services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)

    def test_deleted_pipeline_does_not_count(self, team, pipeline):
        spare = services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])
        services.delete_pipeline(actor=team["owner"], pipeline_id=spare.pk)
        with pytest.raises(Conflict, match="at least one pipeline"):
            services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)

    def test_deals_check_still_applies_with_a_spare(self, team, pipeline, make_deal):
        services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])
        make_deal()
        with pytest.raises(Conflict, match="pipeline has deals"):
            services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
