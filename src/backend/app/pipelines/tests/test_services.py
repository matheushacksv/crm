import pytest

from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Role
from app.pipelines import services
from app.pipelines.models import Pipeline, Stage

pytestmark = pytest.mark.django_db


@pytest.fixture
def spare(team):
    """A second pipeline, so tests can delete `pipeline` (the last one can't go)."""
    return services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])


MANAGERS = ["owner", "admin"]
ALL_ROLES = ["owner", "admin", "member"]


@pytest.fixture
def pipeline(team) -> Pipeline:
    return services.create_pipeline(
        actor=team["owner"], name="Sales", stages=["Lead", "Qualified", "Won"]
    )


@pytest.fixture
def stages(pipeline) -> list[Stage]:
    return list(pipeline.stages.order_by("position"))


@pytest.fixture
def outsider(make_user, make_membership):
    other = Company.objects.create(name="Globex")
    return make_membership(make_user("out@example.com"), other, Role.OWNER)


def names(pipeline) -> list[str]:
    return [s.name for s in Stage.objects.filter(pipeline=pipeline).order_by("position")]


def positions(pipeline) -> list[int]:
    return [s.position for s in Stage.objects.filter(pipeline=pipeline).order_by("position")]


class TestCreatePipeline:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, team, role):
        pipeline = services.create_pipeline(
            actor=team[role], name="  Support ", stages=["A", "B", "C"]
        )
        assert pipeline.name == "Support"
        assert pipeline.company == team[role].company
        assert pipeline.owner is None
        assert names(pipeline) == ["A", "B", "C"]
        assert positions(pipeline) == [0, 1, 2]

    def test_forbidden_for_member(self, team):
        with pytest.raises(NotAllowed):
            services.create_pipeline(actor=team["member"], name="X", stages=["S"])
        assert not Pipeline.objects.exists()

    def test_requires_at_least_one_stage(self, team):
        with pytest.raises(InvalidData, match="at least one stage"):
            services.create_pipeline(actor=team["owner"], name="Empty", stages=[])
        assert not Pipeline.objects.exists()

    def test_duplicate_name_conflicts(self, team, pipeline):
        with pytest.raises(Conflict, match="already exists"):
            services.create_pipeline(actor=team["admin"], name="Sales", stages=["S"])

    def test_same_name_in_other_company_is_fine(self, outsider, pipeline):
        assert (
            services.create_pipeline(actor=outsider, name="Sales", stages=["S"]).pk != pipeline.pk
        )

    def test_name_is_reusable_after_delete(self, team, pipeline, spare):
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        assert services.create_pipeline(actor=team["owner"], name="Sales", stages=["S"])

    def test_integrity_error_fallback(self, team, pipeline, monkeypatch):
        # Simulates losing the race between the explicit check and the insert.
        monkeypatch.setattr(services, "_name_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            services.create_pipeline(actor=team["owner"], name="Sales", stages=["S"])

    @pytest.mark.parametrize(("name", "stages"), [("  ", ["A"]), ("Ok", ["Fine", " "]), ("Ok", [])])
    def test_blank_names_are_invalid(self, team, name, stages):
        with pytest.raises(InvalidData):
            services.create_pipeline(actor=team["owner"], name=name, stages=stages)
        assert not Pipeline.objects.exists()


class TestReadPipelines:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_any_member_can_read(self, team, pipeline, role):
        assert list(services.list_pipelines(team[role])) == [pipeline]
        assert services.get_pipeline(team[role], pipeline.pk) == pipeline

    def test_isolation(self, outsider, pipeline):
        assert not services.list_pipelines(outsider).exists()
        with pytest.raises(NotFound):
            services.get_pipeline(outsider, pipeline.pk)

    def test_deleted_is_hidden(self, team, pipeline, spare):
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        assert list(services.list_pipelines(team["owner"])) == [spare]
        with pytest.raises(NotFound):
            services.get_pipeline(team["owner"], pipeline.pk)


class TestUpdatePipeline:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, team, pipeline, role):
        updated = services.update_pipeline(actor=team[role], pipeline_id=pipeline.pk, name="New")
        assert updated.name == "New"
        pipeline.refresh_from_db()
        assert pipeline.name == "New"

    def test_forbidden_for_member(self, team, pipeline):
        with pytest.raises(NotAllowed):
            services.update_pipeline(actor=team["member"], pipeline_id=pipeline.pk, name="New")

    def test_same_name_on_itself_is_ok(self, team, pipeline):
        services.update_pipeline(actor=team["owner"], pipeline_id=pipeline.pk, name="Sales")

    def test_duplicate_conflicts(self, team, pipeline):
        other = services.create_pipeline(actor=team["owner"], name="Other", stages=["S"])
        with pytest.raises(Conflict):
            services.update_pipeline(actor=team["owner"], pipeline_id=other.pk, name="Sales")

    def test_integrity_error_fallback(self, team, pipeline, monkeypatch):
        other = services.create_pipeline(actor=team["owner"], name="Other", stages=["S"])
        monkeypatch.setattr(services, "_name_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            services.update_pipeline(actor=team["owner"], pipeline_id=other.pk, name="Sales")

    def test_blank_is_invalid(self, team, pipeline):
        with pytest.raises(InvalidData):
            services.update_pipeline(actor=team["owner"], pipeline_id=pipeline.pk, name=" ")

    def test_isolation(self, outsider, pipeline):
        with pytest.raises(NotFound):
            services.update_pipeline(actor=outsider, pipeline_id=pipeline.pk, name="Hack")

    def test_deleted_is_not_found(self, team, pipeline, spare):
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        with pytest.raises(NotFound):
            services.update_pipeline(actor=team["owner"], pipeline_id=pipeline.pk, name="X")


class TestDeletePipeline:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed_soft_deletes_stages_too(self, team, pipeline, role, spare):
        services.delete_pipeline(actor=team[role], pipeline_id=pipeline.pk)
        assert list(Pipeline.objects.all()) == [spare]
        assert list(Stage.objects.all()) == list(spare.stages.all())
        assert Pipeline.all_objects.filter(pk=pipeline.pk).exists()
        assert Stage.all_objects.filter(pipeline=pipeline).count() == 3

    def test_forbidden_for_member(self, team, pipeline):
        with pytest.raises(NotAllowed):
            services.delete_pipeline(actor=team["member"], pipeline_id=pipeline.pk)
        assert Pipeline.objects.filter(pk=pipeline.pk).exists()

    def test_isolation(self, outsider, pipeline):
        with pytest.raises(NotFound):
            services.delete_pipeline(actor=outsider, pipeline_id=pipeline.pk)
        assert Pipeline.objects.filter(pk=pipeline.pk).exists()

    def test_twice_is_not_found(self, team, pipeline, spare):
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        with pytest.raises(NotFound):
            services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)


class TestReadStages:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_any_member_can_read(self, team, pipeline, stages, role):
        assert list(services.list_stages(team[role], pipeline.pk)) == stages
        assert services.get_stage(team[role], pipeline.pk, stages[0].pk) == stages[0]

    def test_isolation(self, outsider, pipeline, stages):
        with pytest.raises(NotFound):
            services.list_stages(outsider, pipeline.pk)
        with pytest.raises(NotFound):
            services.get_stage(outsider, pipeline.pk, stages[0].pk)

    def test_stage_of_another_pipeline_is_not_found(self, team, pipeline, stages):
        other = services.create_pipeline(actor=team["owner"], name="Other", stages=["X"])
        with pytest.raises(NotFound):
            services.get_stage(team["owner"], other.pk, stages[0].pk)

    def test_deleted_stage_is_not_found(self, team, pipeline, stages):
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk)
        with pytest.raises(NotFound):
            services.get_stage(team["owner"], pipeline.pk, stages[0].pk)
        assert len(services.list_stages(team["owner"], pipeline.pk)) == 2

    def test_deleted_pipeline_stages_not_found(self, team, pipeline, spare):
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        with pytest.raises(NotFound):
            services.list_stages(team["owner"], pipeline.pk)


class TestCreateStage:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed_appends(self, team, pipeline, role):
        stage = services.create_stage(
            actor=team[role], pipeline_id=pipeline.pk, name=" Lost ", probability=0, rotting_days=7
        )
        assert (stage.name, stage.position, stage.probability, stage.rotting_days) == (
            "Lost",
            3,
            0,
            7,
        )
        assert stage.company == pipeline.company
        assert positions(pipeline) == [0, 1, 2, 3]

    def test_forbidden_for_member(self, team, pipeline):
        with pytest.raises(NotAllowed):
            services.create_stage(actor=team["member"], pipeline_id=pipeline.pk, name="X")

    def test_insert_in_the_middle(self, team, pipeline):
        stage = services.create_stage(
            actor=team["owner"], pipeline_id=pipeline.pk, name="Mid", position=1
        )
        assert stage.position == 1
        assert names(pipeline) == ["Lead", "Mid", "Qualified", "Won"]
        assert positions(pipeline) == [0, 1, 2, 3]

    def test_insert_at_start(self, team, pipeline):
        services.create_stage(actor=team["owner"], pipeline_id=pipeline.pk, name="0", position=0)
        assert names(pipeline) == ["0", "Lead", "Qualified", "Won"]

    @pytest.mark.parametrize(("position", "expected"), [(99, 3), (-5, 0)])
    def test_position_is_clamped(self, team, pipeline, position, expected):
        stage = services.create_stage(
            actor=team["owner"], pipeline_id=pipeline.pk, name="C", position=position
        )
        assert stage.position == expected
        assert positions(pipeline) == [0, 1, 2, 3]

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"probability": 101},
            {"probability": -1},
            {"rotting_days": 0},
            {"name": "  "},
        ],
    )
    def test_invalid_values(self, team, pipeline, kwargs):
        with pytest.raises(InvalidData):
            services.create_stage(
                actor=team["owner"], pipeline_id=pipeline.pk, **{"name": "X", **kwargs}
            )
        assert Stage.objects.count() == 3

    def test_isolation(self, outsider, pipeline):
        with pytest.raises(NotFound):
            services.create_stage(actor=outsider, pipeline_id=pipeline.pk, name="X")

    def test_deleted_pipeline_is_not_found(self, team, pipeline, spare):
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        with pytest.raises(NotFound):
            services.create_stage(actor=team["owner"], pipeline_id=pipeline.pk, name="X")


class TestUpdateStage:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, team, pipeline, stages, role):
        stage = services.update_stage(
            actor=team[role],
            pipeline_id=pipeline.pk,
            stage_id=stages[0].pk,
            name=" Cold ",
            probability=10,
            rotting_days=3,
        )
        stage.refresh_from_db()
        assert (stage.name, stage.probability, stage.rotting_days) == ("Cold", 10, 3)

    def test_rotting_days_can_be_cleared(self, team, pipeline, stages):
        services.update_stage(
            actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk, rotting_days=3
        )
        stage = services.update_stage(
            actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk, rotting_days=None
        )
        assert stage.rotting_days is None

    def test_forbidden_for_member(self, team, pipeline, stages):
        with pytest.raises(NotAllowed):
            services.update_stage(
                actor=team["member"], pipeline_id=pipeline.pk, stage_id=stages[0].pk, name="X"
            )

    @pytest.mark.parametrize("field", ["position", "pipeline", "company", "bogus"])
    def test_unknown_field(self, team, pipeline, stages, field):
        with pytest.raises(InvalidData, match=field):
            services.update_stage(
                actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk, **{field: 1}
            )

    @pytest.mark.parametrize(
        "kwargs", [{"probability": 101}, {"probability": -1}, {"rotting_days": 0}, {"name": ""}]
    )
    def test_invalid_values(self, team, pipeline, stages, kwargs):
        with pytest.raises(InvalidData):
            services.update_stage(
                actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk, **kwargs
            )

    def test_isolation(self, outsider, pipeline, stages):
        with pytest.raises(NotFound):
            services.update_stage(
                actor=outsider, pipeline_id=pipeline.pk, stage_id=stages[0].pk, name="X"
            )


class TestDeleteStage:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed_and_renumbers(self, team, pipeline, stages, role):
        services.delete_stage(actor=team[role], pipeline_id=pipeline.pk, stage_id=stages[0].pk)
        assert [(s.name, s.position) for s in services.list_stages(team[role], pipeline.pk)] == [
            ("Qualified", 0),
            ("Won", 1),
        ]
        assert Stage.all_objects.filter(pk=stages[0].pk, deleted_at__isnull=False).exists()

    def test_delete_last_in_order(self, team, pipeline, stages):
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[2].pk)
        assert positions(pipeline) == [0, 1]

    def test_forbidden_for_member(self, team, pipeline, stages):
        with pytest.raises(NotAllowed):
            services.delete_stage(
                actor=team["member"], pipeline_id=pipeline.pk, stage_id=stages[0].pk
            )

    def test_refuses_last_stage(self, team):
        single = services.create_pipeline(actor=team["owner"], name="One", stages=["Only"])
        only = single.stages.get()
        with pytest.raises(Conflict, match="at least one stage"):
            services.delete_stage(actor=team["owner"], pipeline_id=single.pk, stage_id=only.pk)
        assert Stage.objects.filter(pk=only.pk).exists()

    def test_isolation(self, outsider, pipeline, stages):
        with pytest.raises(NotFound):
            services.delete_stage(actor=outsider, pipeline_id=pipeline.pk, stage_id=stages[0].pk)

    def test_wrong_pipeline_is_not_found(self, team, pipeline, stages):
        other = services.create_pipeline(actor=team["owner"], name="Other", stages=["X", "Y"])
        with pytest.raises(NotFound):
            services.delete_stage(actor=team["owner"], pipeline_id=other.pk, stage_id=stages[0].pk)


class TestReorderStages:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, team, pipeline, stages, role):
        ids = [stages[2].pk, stages[0].pk, stages[1].pk]
        result = services.reorder_stages(actor=team[role], pipeline_id=pipeline.pk, stage_ids=ids)
        assert [s.pk for s in result] == ids
        assert [s.position for s in result] == [0, 1, 2]
        assert names(pipeline) == ["Won", "Lead", "Qualified"]

    def test_same_order_is_a_noop(self, team, pipeline, stages):
        result = services.reorder_stages(
            actor=team["owner"], pipeline_id=pipeline.pk, stage_ids=[s.pk for s in stages]
        )
        assert result == stages

    def test_forbidden_for_member(self, team, pipeline, stages):
        with pytest.raises(NotAllowed):
            services.reorder_stages(
                actor=team["member"], pipeline_id=pipeline.pk, stage_ids=[s.pk for s in stages]
            )

    def test_invalid_id_lists(self, team, pipeline, stages):
        other = services.create_pipeline(actor=team["owner"], name="Other", stages=["X"])
        foreign = other.stages.get().pk
        a, b, c = (s.pk for s in stages)
        for ids in ([a, b], [a, b, c, foreign], [a, b, foreign], [a, a, b, c], [a, a, b], []):
            with pytest.raises(InvalidData, match="exactly once"):
                services.reorder_stages(actor=team["owner"], pipeline_id=pipeline.pk, stage_ids=ids)
        assert names(pipeline) == ["Lead", "Qualified", "Won"]

    def test_deleted_stage_cannot_be_listed(self, team, pipeline, stages):
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk)
        with pytest.raises(InvalidData):
            services.reorder_stages(
                actor=team["owner"], pipeline_id=pipeline.pk, stage_ids=[s.pk for s in stages]
            )

    def test_isolation(self, outsider, pipeline, stages):
        with pytest.raises(NotFound):
            services.reorder_stages(
                actor=outsider, pipeline_id=pipeline.pk, stage_ids=[s.pk for s in stages]
            )


class TestStaffServices:
    def test_soft_delete_pipeline_shares_one_timestamp(self, pipeline, stages, spare):
        services.soft_delete_pipeline(pipeline)
        stamps = set(
            Stage.all_objects.filter(pipeline=pipeline).values_list("deleted_at", flat=True)
        )
        assert stamps == {pipeline.deleted_at}
        assert Pipeline.all_objects.get(pk=pipeline.pk).deleted_at == pipeline.deleted_at

    def test_restore_pipeline_only_restores_stages_deleted_with_it(
        self, team, pipeline, stages, spare
    ):
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk)
        services.soft_delete_pipeline(pipeline)
        services.restore_pipeline(pipeline)
        assert not pipeline.is_deleted
        assert list(services.list_stages(team["owner"], pipeline.pk)) == stages[1:]
        assert positions(pipeline) == [0, 1]
        assert Stage.all_objects.get(pk=stages[0].pk).is_deleted

    def test_restore_alive_pipeline_is_a_noop(self, pipeline):
        services.restore_pipeline(pipeline)
        assert Pipeline.objects.filter(pk=pipeline.pk).exists()

    def test_restore_pipeline_name_conflict(self, team, pipeline, spare):
        services.soft_delete_pipeline(pipeline)
        services.create_pipeline(actor=team["owner"], name="Sales", stages=["S"])
        with pytest.raises(Conflict, match="already exists"):
            services.restore_pipeline(pipeline)
        assert Pipeline.all_objects.get(pk=pipeline.pk).is_deleted
        assert not Stage.objects.filter(pipeline=pipeline).exists()

    def test_soft_delete_stage_refuses_last(self, team):
        single = services.create_pipeline(actor=team["owner"], name="One", stages=["Only"])
        with pytest.raises(Conflict, match="at least one stage"):
            services.soft_delete_stage(single.stages.get())

    def test_soft_delete_and_restore_stage(self, pipeline, stages):
        services.soft_delete_stage(stages[0])
        assert positions(pipeline) == [0, 1]
        services.restore_stage(stages[0])
        assert names(pipeline) == ["Qualified", "Won", "Lead"]
        assert positions(pipeline) == [0, 1, 2]
        assert stages[0].position == 2

    def test_restore_stage_of_deleted_pipeline(self, pipeline, stages, spare):
        services.soft_delete_pipeline(pipeline)
        with pytest.raises(Conflict, match="Restore the pipeline first"):
            services.restore_stage(Stage.all_objects.get(pk=stages[0].pk))


class TestCreateDefaultPipeline:
    def test_seeds_sales_pipeline_with_ordered_stages(self, company):
        pipeline = services.create_default_pipeline(company)
        assert pipeline.company == company
        assert pipeline.name == services.DEFAULT_PIPELINE_NAME
        stages = list(Stage.objects.filter(pipeline=pipeline).order_by("position"))
        assert [(s.name, s.probability) for s in stages] == list(services.DEFAULT_STAGES)
        assert [s.position for s in stages] == list(range(len(services.DEFAULT_STAGES)))
        assert all(s.company == company for s in stages)

    def test_is_visible_to_the_tenant_only(self, team, outsider):
        services.create_default_pipeline(team["owner"].company)
        assert services.list_pipelines(team["member"]).count() == 1
        assert not services.list_pipelines(outsider).exists()


class TestDuplicatePipeline:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_copies_alive_stages_in_order(self, team, pipeline, stages, role):
        services.update_stage(
            actor=team["owner"],
            pipeline_id=pipeline.pk,
            stage_id=stages[1].pk,
            probability=33,
            rotting_days=5,
        )
        services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[0].pk)

        copy = services.duplicate_pipeline(actor=team[role], pipeline_id=pipeline.pk)

        assert copy.pk != pipeline.pk
        assert copy.name == "Sales (cópia)"
        assert [(s.name, s.probability, s.rotting_days, s.position) for s in copy.stages.all()] == [
            ("Qualified", 33, 5, 0),
            ("Won", 100, None, 1),
        ]
        assert names(pipeline) == ["Qualified", "Won"]

    def test_name_gets_a_counter_when_taken(self, team, pipeline):
        names_ = [
            services.duplicate_pipeline(actor=team["owner"], pipeline_id=pipeline.pk).name
            for _ in range(3)
        ]
        assert names_ == ["Sales (cópia)", "Sales (cópia 2)", "Sales (cópia 3)"]

    def test_long_name_is_truncated_to_100(self, team):
        long = services.create_pipeline(actor=team["owner"], name="x" * 100, stages=["A"])
        first = services.duplicate_pipeline(actor=team["owner"], pipeline_id=long.pk)
        second = services.duplicate_pipeline(actor=team["owner"], pipeline_id=long.pk)
        assert first.name == "x" * 92 + " (cópia)"
        assert second.name == "x" * 90 + " (cópia 2)"
        assert len(first.name) == len(second.name) == 100

    def test_deals_are_not_copied(self, team, pipeline, stages):
        from app.deals import services as deal_services
        from app.people import services as people_services

        person = people_services.create_person(actor=team["owner"], name="Ann")
        deal_services.create_deal(
            actor=team["owner"],
            name="D",
            pipeline_id=pipeline.pk,
            stage_id=stages[0].pk,
            person_id=person.pk,
        )
        copy = services.duplicate_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        assert deal_services.Deal.objects.filter(pipeline=copy).count() == 0

    def test_forbidden_for_member(self, team, pipeline):
        with pytest.raises(NotAllowed):
            services.duplicate_pipeline(actor=team["member"], pipeline_id=pipeline.pk)

    def test_isolation_and_deleted(self, team, outsider, pipeline):
        with pytest.raises(NotFound):
            services.duplicate_pipeline(actor=outsider, pipeline_id=pipeline.pk)
        services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])
        services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        with pytest.raises(NotFound):
            services.duplicate_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)

    def test_race_on_the_name_is_a_conflict(self, team, pipeline, monkeypatch):
        monkeypatch.setattr(services, "_name_taken", lambda *a, **k: False)
        services.duplicate_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
        with pytest.raises(Conflict, match="already exists"):
            services.duplicate_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
