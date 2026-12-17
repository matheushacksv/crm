"""A deal cannot enter a stage while a field required there is empty."""

from decimal import Decimal

import pytest

from app.common.exceptions import InvalidData
from app.customfields import services as field_services
from app.deals import services
from app.deals.models import Deal
from app.people import services as people_services
from app.pipelines import services as pipeline_services
from app.tags import services as tag_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def stages(team):
    pipeline = pipeline_services.create_pipeline(
        actor=team["owner"], name="Sales", stages=["New", "Qualified", "Closing"]
    )
    return list(pipeline.stages.all())


@pytest.fixture
def person(team):
    return people_services.create_person(actor=team["owner"], name="Wagner Vinicius")


@pytest.fixture
def rules(team, stages):
    """Value required in Qualified; custom field "Budget" required in Qualified."""
    owner = team["owner"]
    field_services.update_standard_field(
        actor=owner, key="value", is_required=True, all_stages=False, stage_ids=[stages[1].pk]
    )
    budget = field_services.create_field(
        actor=owner,
        entity="deal",
        name="Budget",
        field_type="text",
        is_required=True,
        all_stages=False,
        stage_ids=[stages[1].pk],
    )
    return budget


def create(team, stages, person, index=0, **extra):
    return services.create_deal(
        actor=team["owner"],
        name="d",
        pipeline_id=stages[0].pipeline_id,
        stage_id=stages[index].pk,
        person_id=person.pk,
        **extra,
    )


def move(team, deal, stage, **extra):
    return services.update_deal(actor=team["owner"], deal_id=deal.pk, stage_id=stage.pk, **extra)


MESSAGE = "Fill in the required fields for this stage: Value, Budget."


class TestCreate:
    def test_blocked_when_initial_stage_requires_empty_fields(self, team, stages, person, rules):
        with pytest.raises(InvalidData) as error:
            create(team, stages, person, index=1)
        assert error.value.detail == MESSAGE
        assert not Deal.objects.exists()

    def test_allowed_when_filled_or_not_required(self, team, stages, person, rules):
        create(team, stages, person, index=0)
        deal = create(
            team,
            stages,
            person,
            index=1,
            value=Decimal("10"),
            custom_fields={rules.key: "x"},
        )
        assert deal.stage_id == stages[1].pk


class TestUpdate:
    def test_move_blocked_then_allowed(self, team, stages, person, rules):
        deal = create(team, stages, person)
        with pytest.raises(InvalidData) as error:
            move(team, deal, stages[1])
        assert error.value.detail == MESSAGE
        assert Deal.objects.get(pk=deal.pk).stage_id == stages[0].pk
        moved = move(team, deal, stages[1], value=Decimal("5"), custom_fields={rules.key: "x"})
        assert moved.stage_id == stages[1].pk

    def test_patch_filling_in_the_same_request_passes(self, team, stages, person, rules):
        deal = create(team, stages, person)
        update = services.update_deal(
            actor=team["owner"],
            deal_id=deal.pk,
            stage_id=stages[1].pk,
            value=Decimal("1"),
            custom_fields={rules.key: "x"},
        )
        assert update.stage_id == stages[1].pk

    def test_missing_person_and_tags_use_the_final_state(self, team, stages, person):
        owner = team["owner"]
        for key in ("person", "tags"):
            field_services.update_standard_field(
                actor=owner, key=key, is_required=True, all_stages=False, stage_ids=[stages[2].pk]
            )
        deal = create(team, stages, person)
        with pytest.raises(InvalidData, match="Tags"):
            move(team, deal, stages[2])
        tag = tag_services.create_tag(actor=owner, entity="deal", name="Hot")
        assert move(team, deal, stages[2], tag_ids=[tag.pk]).stage_id == stages[2].pk

    def test_pipeline_change_is_a_stage_change(self, team, stages, person, rules):
        deal = create(team, stages, person)
        other = pipeline_services.create_pipeline(actor=team["owner"], name="Other", stages=["Z"])
        field_services.update_standard_field(
            actor=team["owner"],
            key="owner",
            is_required=True,
            all_stages=False,
            stage_ids=[other.stages.get().pk],
        )
        Deal.objects.filter(pk=deal.pk).update(owner=None)
        with pytest.raises(InvalidData, match="Owner"):
            services.update_deal(
                actor=team["owner"],
                deal_id=deal.pk,
                pipeline_id=other.pk,
                stage_id=other.stages.get().pk,
            )

    def test_staying_in_the_stage_is_allowed(self, team, stages, person, rules):
        deal = create(
            team, stages, person, index=1, value=Decimal("3"), custom_fields={rules.key: "x"}
        )
        cleared = services.update_deal(
            actor=team["owner"],
            deal_id=deal.pk,
            value=Decimal("0"),
            custom_fields={rules.key: None},
            stage_id=stages[1].pk,
        )
        assert (cleared.value, cleared.custom_fields) == (0, {})

    def test_stage_deletion_move_is_not_blocked(self, team, stages, person, rules):
        deal = create(team, stages, person, index=2)
        pipeline_services.delete_stage(
            actor=team["owner"],
            pipeline_id=stages[0].pipeline_id,
            stage_id=stages[2].pk,
            move_to_stage_id=stages[1].pk,
        )
        assert Deal.objects.get(pk=deal.pk).stage_id == stages[1].pk


class TestBulk:
    def test_bulk_move_is_blocked_all_or_nothing(self, team, stages, person, rules):
        ok = create(team, stages, person)
        bad = create(team, stages, person)
        # `ok` gets the value and budget; `bad` stays empty.
        services.update_deal(
            actor=team["owner"],
            deal_id=ok.pk,
            value=Decimal("1"),
            custom_fields={rules.key: "x"},
        )
        qs = services.select_deals(team["owner"], ids=[ok.pk, bad.pk])
        with pytest.raises(InvalidData, match="Value, Budget"):
            services.bulk_update_deals(
                actor=team["owner"], deals=qs, changes={"stage_id": stages[1].pk}
            )
        assert set(Deal.objects.values_list("stage_id", flat=True)) == {stages[0].pk}
        qs = services.select_deals(team["owner"], ids=[ok.pk])
        services.bulk_update_deals(
            actor=team["owner"], deals=qs, changes={"stage_id": stages[1].pk}
        )
        assert Deal.objects.get(pk=ok.pk).stage_id == stages[1].pk
