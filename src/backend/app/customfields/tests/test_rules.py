"""Important / required / stages settings and `missing_required_fields`."""

from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.common.exceptions import InvalidData, NotAllowed
from app.companies.models import Company, Role
from app.corporations import services as corp_services
from app.customfields import services
from app.customfields.models import StandardDealField
from app.deals.models import Deal
from app.people import services as people_services
from app.pipelines import services as pipeline_services
from app.tags import services as tag_services

pytestmark = pytest.mark.django_db

MANAGERS = ["owner", "admin"]
ALL_ROLES = ["owner", "admin", "member"]


@pytest.fixture
def stages(team):
    pipeline = pipeline_services.create_pipeline(
        actor=team["owner"], name="Sales", stages=["New", "Won it", "Third"]
    )
    return list(pipeline.stages.all())


@pytest.fixture
def outsider_stage(make_user, make_membership):
    other = Company.objects.create(name="Globex")
    owner = make_membership(make_user("out@example.com"), other, Role.OWNER)
    return pipeline_services.create_pipeline(actor=owner, name="Theirs", stages=["X"]).stages.get()


def deal_field(actor, name="Source", **extra):
    return services.create_field(actor=actor, entity="deal", name=name, field_type="text", **extra)


def blank_deal(team) -> Deal:
    return Deal(company=team["owner"].company)


class TestCustomFieldRules:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_managers_set_and_replace(self, team, stages, role):
        field = deal_field(
            team[role],
            is_important=True,
            is_required=True,
            all_stages=False,
            stage_ids=[stages[0].pk] * 2,
        )
        assert field.is_important
        assert list(field.stages.all()) == [stages[0]]
        updated = services.update_field(
            actor=team[role],
            field_id=field.pk,
            is_required=True,
            all_stages=False,
            stage_ids=[stages[1].pk],
        )
        assert list(updated.stages.all()) == [stages[1]]
        updated = services.update_field(
            actor=team[role],
            field_id=field.pk,
            is_important=False,
            is_required=False,
            all_stages=True,
        )
        assert (updated.is_important, updated.stages.count()) == (False, 0)

    def test_member_cannot(self, team, stages):
        field = deal_field(team["owner"])
        with pytest.raises(NotAllowed):
            services.update_field(
                actor=team["member"],
                field_id=field.pk,
                is_required=True,
                all_stages=False,
                stage_ids=[stages[0].pk],
            )

    @pytest.mark.parametrize("entity", ["person", "corporation"])
    def test_deal_only(self, team, stages, entity):
        with pytest.raises(InvalidData, match="only apply to deal fields"):
            services.create_field(
                actor=team["owner"], entity=entity, name="X", field_type="text", is_important=True
            )
        field = services.create_field(
            actor=team["owner"], entity=entity, name="X", field_type="text"
        )
        for change in (
            {"is_important": True},
            {"is_required": True},
            {"all_stages": False, "stage_ids": [stages[0].pk]},
        ):
            with pytest.raises(InvalidData, match="only apply to deal fields"):
                services.update_field(actor=team["owner"], field_id=field.pk, **change)
        services.update_field(
            actor=team["owner"],
            field_id=field.pk,
            is_important=False,
            is_required=False,
            all_stages=True,
        )

    def test_foreign_stage_is_rejected(self, team, outsider_stage):
        with pytest.raises(InvalidData, match="Unknown stage"):
            deal_field(
                team["owner"], is_required=True, all_stages=False, stage_ids=[outsider_stage.pk]
            )
        field = deal_field(team["owner"])
        with pytest.raises(InvalidData, match="Unknown stage"):
            services.update_field(
                actor=team["owner"],
                field_id=field.pk,
                is_required=True,
                all_stages=False,
                stage_ids=[outsider_stage.pk],
            )

    def test_deleted_stage_is_rejected_and_ignored(self, team, stages):
        field = deal_field(
            team["owner"], is_required=True, all_stages=False, stage_ids=[stages[2].pk]
        )
        pipeline_services.delete_stage(
            actor=team["owner"], pipeline_id=stages[0].pipeline_id, stage_id=stages[2].pk
        )
        assert list(services.get_field(team["owner"], field.pk).stages.all()) == []
        with pytest.raises(InvalidData, match="Unknown stage"):
            services.update_field(
                actor=team["owner"],
                field_id=field.pk,
                is_required=True,
                all_stages=False,
                stage_ids=[stages[2].pk],
            )


class TestStandardFields:
    def test_list_defaults_to_all_five_in_order(self, team):
        assert services.list_standard_fields(team["member"]) == [
            {
                "key": key,
                "is_important": False,
                "is_required": False,
                "all_stages": True,
                "stage_ids": [],
            }
            for key in ("value", "person", "corporation", "owner", "tags")
        ]

    @pytest.mark.parametrize("role", MANAGERS)
    def test_managers_update_lazily_and_replace(self, team, stages, role):
        assert not StandardDealField.objects.exists()
        item = services.update_standard_field(
            actor=team[role],
            key="value",
            is_important=True,
            is_required=True,
            all_stages=False,
            stage_ids=[stages[1].pk],
        )
        assert item == {
            "key": "value",
            "is_important": True,
            "is_required": True,
            "all_stages": False,
            "stage_ids": [stages[1].pk],
        }
        item = services.update_standard_field(
            actor=team[role],
            key="value",
            is_required=True,
            all_stages=False,
            stage_ids=[stages[0].pk, stages[0].pk],
        )
        assert item["is_important"] is True
        assert item["stage_ids"] == [stages[0].pk]
        assert StandardDealField.objects.count() == 1
        assert services.list_standard_fields(team["member"])[0] == item

    def test_member_cannot(self, team):
        with pytest.raises(NotAllowed):
            services.update_standard_field(actor=team["member"], key="value", is_important=True)

    def test_invalid_key_attribute_and_stage(self, team, outsider_stage):
        with pytest.raises(InvalidData, match="Unknown standard field"):
            services.update_standard_field(actor=team["owner"], key="nope", is_important=True)
        with pytest.raises(InvalidData, match="Unknown field attributes"):
            services.update_standard_field(actor=team["owner"], key="value", other=1)
        with pytest.raises(InvalidData, match="Unknown stage"):
            services.update_standard_field(
                actor=team["owner"],
                key="value",
                is_required=True,
                all_stages=False,
                stage_ids=[outsider_stage.pk],
            )
        assert not StandardDealField.objects.exists()

    def test_tenant_isolation(self, team, stages, make_user, make_membership):
        services.update_standard_field(actor=team["owner"], key="owner", is_important=True)
        other = Company.objects.create(name="Globex")
        owner = make_membership(make_user("g@example.com"), other, Role.OWNER)
        assert not any(i["is_important"] for i in services.list_standard_fields(owner))

    def test_deleted_stage_is_ignored_in_output(self, team, stages):
        services.update_standard_field(
            actor=team["owner"],
            key="tags",
            is_required=True,
            all_stages=False,
            stage_ids=[stages[2].pk],
        )
        pipeline_services.delete_stage(
            actor=team["owner"], pipeline_id=stages[0].pipeline_id, stage_id=stages[2].pk
        )
        assert services.list_standard_fields(team["owner"])[4]["stage_ids"] == []


class TestMissingRequiredFields:
    def test_nothing_required(self, team, stages):
        assert services.missing_required_fields(blank_deal(team), stages[0]) == []

    def test_each_standard_field_and_order(self, team, stages):
        owner = team["owner"]
        for key in ("tags", "owner", "corporation", "value"):
            services.update_standard_field(
                actor=owner, key=key, is_required=True, all_stages=False, stage_ids=[stages[0].pk]
            )
        services.update_standard_field(
            actor=owner, key="person", is_required=True, all_stages=False, stage_ids=[stages[1].pk]
        )
        person = people_services.create_person(actor=owner, name="Ann")
        deal = Deal.objects.create(
            company=owner.company,
            name="d",
            pipeline=stages[0].pipeline,
            stage=stages[0],
            person=person,
            stage_changed_at=timezone.now(),
        )
        assert services.missing_required_fields(deal, stages[0]) == [
            "Value",
            "Corporation",
            "Owner",
            "Tags",
        ]
        assert services.missing_required_fields(deal, stages[1]) == []
        assert services.missing_required_fields(blank_deal(team), stages[1]) == ["Person"]
        deal.value = Decimal("1")
        deal.corporation = corp_services.create_corporation(actor=owner, name="Acme")
        deal.owner = owner.user
        deal.save()
        deal.tags.add(tag_services.create_tag(actor=owner, entity="deal", name="Hot"))
        assert services.missing_required_fields(deal, stages[0]) == []

    def test_custom_fields_by_position_skip_deleted_and_other_stages(self, team, stages):
        owner = team["owner"]
        first = deal_field(
            owner, "Zeta", is_required=True, all_stages=False, stage_ids=[stages[0].pk]
        )
        deal_field(owner, "Alpha", is_required=True, all_stages=False, stage_ids=[stages[0].pk])
        gone = deal_field(
            owner, "Gone", is_required=True, all_stages=False, stage_ids=[stages[0].pk]
        )
        deal_field(owner, "Elsewhere", is_required=True, all_stages=False, stage_ids=[stages[1].pk])
        services.delete_field(actor=owner, field_id=gone.pk)
        deal = Deal(company=owner.company, custom_fields={first.key: "x"})
        assert services.missing_required_fields(deal, stages[0]) == ["Alpha"]
        deal.custom_fields = {}
        assert services.missing_required_fields(deal, stages[0]) == ["Zeta", "Alpha"]

    def test_query_count_is_small(self, team, stages):
        owner = team["owner"]
        services.update_standard_field(
            actor=owner, key="tags", is_required=True, all_stages=False, stage_ids=[stages[0].pk]
        )
        deal_field(owner, is_required=True, all_stages=False, stage_ids=[stages[0].pk])
        deal = Deal.objects.create(
            company=owner.company,
            name="d",
            pipeline=stages[0].pipeline,
            stage=stages[0],
            person=people_services.create_person(actor=owner, name="Ann"),
            stage_changed_at=timezone.now(),
        )
        with CaptureQueriesContext(connection) as ctx:
            services.missing_required_fields(deal, stages[0])
        assert len(ctx) == 3


class TestStageScope:
    def test_rename_ignores_stages_deleted_since(self, team, stages):
        owner = team["owner"]
        field = deal_field(owner, all_stages=False, stage_ids=[stages[2].pk])
        pipeline_services.delete_stage(
            actor=owner, pipeline_id=stages[2].pipeline_id, stage_id=stages[2].pk
        )

        services.update_field(actor=owner, field_id=field.pk, name="Origin")

        field.refresh_from_db()
        assert field.name == "Origin"
        with pytest.raises(InvalidData, match="Pick at least one stage"):
            services.update_field(actor=owner, field_id=field.pk, is_required=True)

    def test_all_stages_covers_stages_created_later(self, team, stages):
        owner = team["owner"]
        deal_field(owner, "Source", is_required=True)
        services.update_standard_field(actor=owner, key="person", is_required=True)
        later = pipeline_services.create_pipeline(actor=owner, name="Later", stages=["Z"])
        assert services.missing_required_fields(blank_deal(team), later.stages.get()) == [
            "Person",
            "Source",
        ]

    def test_explicit_set_does_not_cover_a_new_stage(self, team, stages):
        owner = team["owner"]
        deal_field(owner, is_required=True, all_stages=False, stage_ids=[stages[0].pk])
        services.update_standard_field(
            actor=owner, key="person", is_required=True, all_stages=False, stage_ids=[stages[0].pk]
        )
        new = pipeline_services.create_stage(
            actor=owner, pipeline_id=stages[0].pipeline_id, name="Fresh"
        )
        assert services.missing_required_fields(blank_deal(team), new) == []
        assert services.missing_required_fields(blank_deal(team), stages[1]) == []
        assert services.missing_required_fields(blank_deal(team), stages[0]) == ["Person", "Source"]

    def test_not_required_never_blocks(self, team, stages):
        owner = team["owner"]
        deal_field(owner, all_stages=False, stage_ids=[stages[0].pk])
        services.update_standard_field(
            actor=owner, key="person", all_stages=False, stage_ids=[stages[0].pk]
        )
        assert services.missing_required_fields(blank_deal(team), stages[0]) == []

    def test_all_stages_clears_the_set(self, team, stages):
        field = deal_field(team["owner"], all_stages=False, stage_ids=[stages[0].pk])
        updated = services.update_field(actor=team["owner"], field_id=field.pk, all_stages=True)
        assert updated.stages.count() == 0
        item = services.update_standard_field(
            actor=team["owner"], key="person", is_required=True, stage_ids=[stages[0].pk]
        )
        assert (item["all_stages"], item["stage_ids"]) == (True, [])

    def test_resulting_state_is_validated(self, team, stages):
        owner = team["owner"]
        field = deal_field(owner)
        with pytest.raises(InvalidData, match="Pick at least one stage"):
            services.update_field(actor=owner, field_id=field.pk, all_stages=False)
        with pytest.raises(InvalidData, match="Pick at least one stage"):
            deal_field(owner, "Other", all_stages=False)
        with pytest.raises(InvalidData, match="Pick at least one stage"):
            services.update_standard_field(actor=owner, key="value", all_stages=False)
        scoped = deal_field(owner, "Scoped", all_stages=False, stage_ids=[stages[0].pk])
        with pytest.raises(InvalidData, match="Pick at least one stage"):
            services.update_field(actor=owner, field_id=scoped.pk, stage_ids=[])
        # only the flag changes: the stored set is kept
        services.update_field(actor=owner, field_id=scoped.pk, is_required=True)
        assert list(services.get_field(owner, scoped.pk).stages.all()) == [stages[0]]

    def test_query_budget_with_scoped_rules(self, team, stages):
        deal_field(team["owner"], is_required=True, all_stages=False, stage_ids=[stages[0].pk])
        with CaptureQueriesContext(connection) as ctx:
            services.missing_required_fields(blank_deal(team), stages[0])
        assert len(ctx) == 2


def test_migration_converts_old_sets_to_required_in_stages(team, stages):
    import importlib

    from django.apps import apps

    migration = importlib.import_module("app.customfields.migrations.0004_field_stages")
    owner = team["owner"]
    with_set = deal_field(owner, "A")
    with_set.stages.set([stages[0]])
    without = deal_field(owner, "B")
    row = StandardDealField.objects.create(company=owner.company, key="tags")
    row.stages.set([stages[1]])
    migration.set_required_from_stages(apps, None)
    with_set.refresh_from_db()
    without.refresh_from_db()
    row.refresh_from_db()
    assert (with_set.is_required, with_set.all_stages) == (True, False)
    assert (without.is_required, without.all_stages) == (False, True)
    assert (row.is_required, row.all_stages) == (True, False)
    # reverse keeps the sets of "required in some stages" rows and drops the rest
    without.stages.set([stages[2]])
    migration.clear_stages_when_not_required(apps, None)
    assert with_set.stages.count() == 1
    assert row.stages.count() == 1
    assert without.stages.count() == 0
