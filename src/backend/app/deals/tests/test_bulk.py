from decimal import Decimal

import pytest

from app.common.exceptions import InvalidData, NotFound
from app.companies.models import Company, Role
from app.deals import services
from app.deals.models import Deal, DealStatus
from app.people import services as people_services
from app.pipelines import services as pipeline_services
from app.tags import services as tag_services
from app.tags.models import TagEntity

pytestmark = pytest.mark.django_db

ALL_ROLES = ["owner", "admin", "member"]


@pytest.fixture
def pipe(team):
    pipeline = pipeline_services.create_pipeline(
        actor=team["owner"], name="Sales", stages=["New", "Won it"]
    )
    return pipeline, list(pipeline.stages.all())


@pytest.fixture
def person(team):
    return people_services.create_person(actor=team["owner"], name="Wagner Vinicius")


@pytest.fixture
def make_deal(team, pipe, person):
    pipeline, stages = pipe

    def _make(name="Wagner Vinicius", actor=None, pipeline_id=None, stage_id=None, **extra):
        return services.create_deal(
            actor=actor or team["owner"],
            name=name,
            pipeline_id=pipeline_id or pipeline.pk,
            stage_id=stage_id or stages[0].pk,
            person_id=person.pk,
            **extra,
        )

    return _make


@pytest.fixture
def deals(make_deal):
    return [make_deal(f"Wagner Vinicius {i}") for i in range(3)]


@pytest.fixture
def foreign(make_user, make_membership):
    owner = make_membership(
        make_user("out@example.com"), Company.objects.create(name="Globex"), Role.OWNER
    )
    pipeline = pipeline_services.create_pipeline(actor=owner, name="Theirs", stages=["A"])
    eve = people_services.create_person(actor=owner, name="Wagner Vinicius")
    deal = services.create_deal(
        actor=owner,
        name="Secret",
        pipeline_id=pipeline.pk,
        stage_id=pipeline.stages.first().pk,
        person_id=eve.pk,
    )
    return owner, deal


def tag(actor, name):
    return tag_services.create_tag(actor=actor, name=name, entity=TagEntity.DEAL)


def tag_ids(deal):
    return set(Deal.objects.get(pk=deal.pk).tags.values_list("pk", flat=True))


class TestSelect:
    def test_ids(self, team, deals):
        qs = services.select_deals(team["owner"], ids=[deals[0].pk, deals[1].pk])
        assert {d.pk for d in qs} == {deals[0].pk, deals[1].pk}

    def test_unknown_or_foreign_or_deleted_id_is_not_found(self, team, deals, foreign):
        with pytest.raises(NotFound):
            services.select_deals(team["owner"], ids=[deals[0].pk, foreign[1].pk])
        services.delete_deal(actor=team["owner"], deal_id=deals[1].pk)
        with pytest.raises(NotFound):
            services.select_deals(team["owner"], ids=[deals[1].pk])

    def test_select_all_stays_in_the_company(self, team, deals, foreign):
        qs = services.select_deals(team["owner"])
        assert {d.pk for d in qs} == {d.pk for d in deals}

    def test_select_all_with_pipeline_conditions_and_exclude(self, team, pipe, make_deal, deals):
        other = pipeline_services.create_pipeline(actor=team["owner"], name="Other", stages=["X"])
        elsewhere = make_deal(
            "Wagner Vinicius X", pipeline_id=other.pk, stage_id=other.stages.first().pk
        )
        qs = services.select_deals(team["owner"], pipeline_id=other.pk)
        assert [d.pk for d in qs] == [elsewhere.pk]
        qs = services.select_deals(team["owner"], pipeline_id=pipe[0].pk, exclude_ids=[deals[0].pk])
        assert {d.pk for d in qs} == {deals[1].pk, deals[2].pk}
        cond = {
            "all": [
                {"entity": "deal", "field": "name", "operator": "contains", "value": "Vinicius 2"}
            ]
        }
        qs = services.select_deals(team["owner"], conditions=cond)
        assert [d.pk for d in qs] == [deals[2].pk]


class TestBulkUpdate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, team, deals, role):
        actor = team[role]
        qs = services.select_deals(actor, ids=[d.pk for d in deals])
        assert (
            services.bulk_update_deals(actor=actor, deals=qs, changes={"value": Decimal("5")}) == 3
        )
        assert set(Deal.objects.values_list("value", flat=True)) == {5}

    def test_move_pipeline_and_stage(self, team, pipe, deals):
        other = pipeline_services.create_pipeline(actor=team["owner"], name="Other", stages=["X"])
        stage = other.stages.first()
        qs = services.select_deals(team["owner"], ids=[deals[0].pk])
        changes = {"pipeline_id": other.pk, "stage_id": stage.pk}
        services.bulk_update_deals(actor=team["owner"], deals=qs, changes=changes)
        moved = Deal.objects.get(pk=deals[0].pk)
        assert (moved.pipeline_id, moved.stage_id) == (other.pk, stage.pk)

    def test_status_lost_with_reason(self, team, deals):
        qs = services.select_deals(team["owner"])
        changes = {"status": "lost", "lost_reason": "Preço"}
        services.bulk_update_deals(actor=team["owner"], deals=qs, changes=changes)
        assert all(
            d.status == DealStatus.LOST and d.lost_reason == "Preço" for d in Deal.objects.all()
        )

    def test_status_lost_with_other_reason(self, team, deals):
        qs = services.select_deals(team["owner"])
        changes = {"status": "lost", "lost_reason": "Outro", "lost_reason_detail": "SEM verba"}
        services.bulk_update_deals(actor=team["owner"], deals=qs, changes=changes)
        assert {d.lost_reason_detail for d in Deal.objects.all()} == {"Sem verba"}

    def test_tag_modes(self, team, deals):
        a, b, c = (tag(team["owner"], n) for n in "abc")
        qs = lambda: services.select_deals(team["owner"], ids=[d.pk for d in deals])  # noqa: E731

        def run(mode, ids):
            changes = {"tags": {"mode": mode, "ids": [t.pk for t in ids]}}
            services.bulk_update_deals(actor=team["owner"], deals=qs(), changes=changes)

        services.update_deal(actor=team["owner"], deal_id=deals[0].pk, tag_ids=[a.pk])
        run("add", [b])
        assert tag_ids(deals[0]) == {a.pk, b.pk}
        assert tag_ids(deals[1]) == {b.pk}
        run("remove", [a, c])
        assert tag_ids(deals[0]) == {b.pk}
        run("replace", [c])
        assert all(tag_ids(d) == {c.pk} for d in deals)

    def test_invalid_change_rolls_everything_back(self, team, pipe, deals):
        other = pipeline_services.create_pipeline(actor=team["owner"], name="Other", stages=["X"])
        # The stage belongs to another pipeline, so the change is rejected.
        qs = services.select_deals(team["owner"], ids=[d.pk for d in deals])
        changes = {"value": Decimal("9"), "stage_id": other.stages.first().pk}
        with pytest.raises(InvalidData):
            services.bulk_update_deals(actor=team["owner"], deals=qs, changes=changes)
        assert set(Deal.objects.values_list("value", flat=True)) == {0}

    def test_failure_on_a_later_deal_undoes_the_earlier_ones(
        self, team, deals, make_deal, monkeypatch
    ):
        real = services.update_deal
        calls = []

        def flaky(**kw):
            calls.append(kw["deal_id"])
            if len(calls) == 3:
                raise InvalidData("boom")
            return real(**kw)

        monkeypatch.setattr(services, "update_deal", flaky)
        qs = services.select_deals(team["owner"])
        with pytest.raises(InvalidData):
            services.bulk_update_deals(
                actor=team["owner"], deals=qs, changes={"value": Decimal("9")}
            )
        assert set(Deal.objects.values_list("value", flat=True)) == {0}

    def test_too_many(self, team, deals, monkeypatch):
        monkeypatch.setattr(services, "MAX_BULK", 2)
        qs = services.select_deals(team["owner"])
        with pytest.raises(InvalidData, match="max 2"):
            services.bulk_update_deals(
                actor=team["owner"], deals=qs, changes={"value": Decimal("9")}
            )
        assert set(Deal.objects.values_list("value", flat=True)) == {0}


class TestBulkDelete:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, team, deals, role):
        actor = team[role]
        qs = services.select_deals(actor, ids=[deals[0].pk, deals[1].pk])
        assert services.bulk_delete_deals(actor=actor, deals=qs) == 2
        assert list(Deal.objects.values_list("pk", flat=True)) == [deals[2].pk]
        assert Deal.all_objects.count() == 3

    def test_foreign_ids_delete_nothing(self, team, deals, foreign):
        with pytest.raises(NotFound):
            services.select_deals(team["owner"], ids=[deals[0].pk, foreign[1].pk])
        assert Deal.objects.count() == 4

    def test_too_many(self, team, deals, monkeypatch):
        monkeypatch.setattr(services, "MAX_BULK", 2)
        with pytest.raises(InvalidData):
            services.bulk_delete_deals(
                actor=team["owner"], deals=services.select_deals(team["owner"])
            )
        assert Deal.objects.count() == 3
