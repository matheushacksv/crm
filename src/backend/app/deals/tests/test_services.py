import importlib
from decimal import Decimal

import pytest
from django.apps import apps
from django.db import connection
from pghistory.models import Context

from app.common.exceptions import Conflict, InvalidData, NotFound
from app.companies.models import Company, Role
from app.corporations import services as corp_services
from app.deals import services
from app.deals.models import Deal, DealStatus
from app.people import services as people_services
from app.pipelines import services as pipeline_services
from app.tags import services as tag_services

pytestmark = pytest.mark.django_db

ALL_ROLES = ["owner", "admin", "member"]


def make_pipeline(actor, name="Sales"):
    pipeline = pipeline_services.create_pipeline(actor=actor, name=name, stages=["New", "Won it"])
    return pipeline, list(pipeline.stages.all())


@pytest.fixture
def outsider(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    return make_membership(make_user("out@example.com"), globex, Role.OWNER)


@pytest.fixture
def pipe(team):
    return make_pipeline(team["owner"])


@pytest.fixture
def person(team):
    return people_services.create_person(actor=team["owner"], name="Ann")


@pytest.fixture
def corporation(team):
    return corp_services.create_corporation(actor=team["owner"], name="Acme SA")


@pytest.fixture
def deal(team, pipe, person) -> Deal:
    pipeline, stages = pipe
    return services.create_deal(
        actor=team["owner"],
        name="  Big   deal ",
        pipeline_id=pipeline.pk,
        stage_id=stages[0].pk,
        person_id=person.pk,
    )


def update(team, deal, **fields):
    return services.update_deal(actor=team["owner"], deal_id=deal.pk, **fields)


class TestCreate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_create(self, team, pipe, person, role):
        pipeline, stages = pipe
        d = services.create_deal(
            actor=team[role], name="x", pipeline_id=pipeline.pk, stage_id=stages[0].pk,
            person_id=person.pk,
        )  # fmt: skip
        assert d.owner == team[role].user
        assert d.company == team[role].company

    def test_defaults(self, deal, pipe):
        assert deal.name == "Big deal"
        assert deal.value == Decimal("0")
        assert deal.currency == "BRL"
        assert deal.status == DealStatus.OPEN
        assert deal.stage_changed_at is not None
        assert deal.pipeline == pipe[0]
        assert (deal.won_at, deal.lost_at, deal.closed_at, deal.lost_reason) == (
            None,
            None,
            None,
            "",
        )

    def test_corporation_only_and_both(self, team, pipe, person, corporation):
        pipeline, stages = pipe
        kw = {"actor": team["owner"], "pipeline_id": pipeline.pk, "stage_id": stages[0].pk}
        assert services.create_deal(name="a", corporation_id=corporation.pk, **kw).person is None
        both = services.create_deal(
            name="b", person_id=person.pk, corporation_id=corporation.pk, **kw
        )
        assert (both.person, both.corporation) == (person, corporation)

    def test_no_person_nor_corporation(self, team, pipe):
        with pytest.raises(InvalidData, match="needs a person or a corporation"):
            services.create_deal(
                actor=team["owner"], name="x", pipeline_id=pipe[0].pk, stage_id=pipe[1][0].pk
            )

    def test_blank_name(self, team, pipe, person):
        with pytest.raises(InvalidData):
            services.create_deal(
                actor=team["owner"], name=" ", pipeline_id=pipe[0].pk, stage_id=pipe[1][0].pk,
                person_id=person.pk,
            )  # fmt: skip

    def test_value_and_currency(self, team, pipe, person):
        kw = {
            "actor": team["owner"],
            "name": "x",
            "pipeline_id": pipe[0].pk,
            "stage_id": pipe[1][0].pk,
            "person_id": person.pk,
        }
        assert services.create_deal(value=Decimal("10.50"), **kw).value == Decimal("10.50")
        with pytest.raises(InvalidData, match="negative"):
            services.create_deal(value=Decimal("-1"), **kw)
        with pytest.raises(InvalidData, match="currency"):
            services.create_deal(currency="USD", **kw)

    def test_stage_of_other_pipeline(self, team, pipe, person):
        _, other_stages = make_pipeline(team["owner"], "Other")
        with pytest.raises(InvalidData, match=r"The stage must belong to the pipeline."):
            services.create_deal(
                actor=team["owner"], name="x", pipeline_id=pipe[0].pk,
                stage_id=other_stages[0].pk, person_id=person.pk,
            )  # fmt: skip

    def test_unknown_or_deleted_pipeline_and_stage(self, team, pipe, person):
        pipeline, stages = pipe
        kw = {"actor": team["owner"], "name": "x", "person_id": person.pk}
        with pytest.raises(InvalidData, match=r"Unknown pipeline."):
            services.create_deal(pipeline_id=999999, stage_id=stages[0].pk, **kw)
        pipeline_services.delete_stage(
            actor=team["owner"], pipeline_id=pipeline.pk, stage_id=stages[1].pk
        )
        with pytest.raises(InvalidData, match="The stage must belong"):
            services.create_deal(pipeline_id=pipeline.pk, stage_id=stages[1].pk, **kw)

    def test_other_tenant_references(self, team, outsider, pipe, person):
        o_pipe, o_stages = make_pipeline(outsider)
        o_person = people_services.create_person(actor=outsider, name="Bob")
        o_corp = corp_services.create_corporation(actor=outsider, name="Globex SA")
        kw = {"actor": team["owner"], "name": "x"}
        with pytest.raises(InvalidData, match=r"Unknown pipeline."):
            services.create_deal(
                pipeline_id=o_pipe.pk, stage_id=o_stages[0].pk, person_id=person.pk, **kw
            )
        with pytest.raises(InvalidData, match="The stage must belong"):
            services.create_deal(
                pipeline_id=pipe[0].pk, stage_id=o_stages[0].pk, person_id=person.pk, **kw
            )
        with pytest.raises(InvalidData, match=r"Unknown person."):
            services.create_deal(
                pipeline_id=pipe[0].pk, stage_id=pipe[1][0].pk, person_id=o_person.pk, **kw
            )
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            services.create_deal(
                pipeline_id=pipe[0].pk, stage_id=pipe[1][0].pk, corporation_id=o_corp.pk, **kw
            )

    def test_deleted_person_or_corporation(self, team, pipe, person, corporation):
        people_services.delete_person(actor=team["owner"], person_id=person.pk)
        corp_services.delete_corporation(actor=team["owner"], corporation_id=corporation.pk)
        kw = {"actor": team["owner"], "name": "x", "pipeline_id": pipe[0].pk}
        kw["stage_id"] = pipe[1][0].pk
        with pytest.raises(InvalidData, match=r"Unknown person."):
            services.create_deal(person_id=person.pk, **kw)
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            services.create_deal(corporation_id=corporation.pk, **kw)

    def test_owner_rules(self, team, outsider, pipe, person):
        kw = {
            "actor": team["owner"],
            "name": "x",
            "pipeline_id": pipe[0].pk,
            "stage_id": pipe[1][0].pk,
            "person_id": person.pk,
        }
        assert services.create_deal(owner_id=team["member"].user_id, **kw).owner == (
            team["member"].user
        )
        with pytest.raises(InvalidData, match="Owner"):
            services.create_deal(owner_id=outsider.user_id, **kw)

    def test_tags(self, team, outsider, pipe, person):
        kw = {
            "actor": team["owner"],
            "name": "x",
            "pipeline_id": pipe[0].pk,
            "stage_id": pipe[1][0].pk,
            "person_id": person.pk,
        }
        tag = tag_services.create_tag(actor=team["owner"], name="Hot", entity="deal")
        assert list(services.create_deal(tag_ids=[tag.pk], **kw).tags.all()) == [tag]
        wrong = tag_services.create_tag(actor=team["owner"], name="Hot", entity="person")
        foreign = tag_services.create_tag(actor=outsider, name="Hot", entity="deal")
        for bad in (wrong, foreign):
            with pytest.raises(InvalidData, match="Unknown tag ids"):
                services.create_deal(tag_ids=[bad.pk], **kw)


class TestReadAndDelete:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_reads_lists_and_deletes(self, team, deal, role):
        assert services.get_deal(team[role], deal.pk) == deal
        assert list(services.list_deals(team[role])) == [deal]
        services.delete_deal(actor=team[role], deal_id=deal.pk)
        assert not Deal.objects.exists()
        assert Deal.all_objects.get(pk=deal.pk).deleted_at is not None

    def test_list_filters(self, team, deal):
        from django.db.models import Q

        assert list(services.list_deals(team["owner"], filters=Q(name="nope"))) == []
        assert list(services.list_deals(team["owner"], filters=Q(name="Big deal"))) == [deal]

    def test_tenant_isolation(self, outsider, deal):
        assert list(services.list_deals(outsider)) == []
        with pytest.raises(NotFound, match=r"Deal not found."):
            services.get_deal(outsider, deal.pk)
        with pytest.raises(NotFound):
            services.update_deal(actor=outsider, deal_id=deal.pk, name="x")
        with pytest.raises(NotFound):
            services.delete_deal(actor=outsider, deal_id=deal.pk)

    def test_deleted_deal_is_not_found(self, team, deal):
        services.delete_deal(actor=team["owner"], deal_id=deal.pk)
        with pytest.raises(NotFound):
            services.get_deal(team["owner"], deal.pk)


class TestUpdate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, team, deal, role):
        d = services.update_deal(actor=team[role], deal_id=deal.pk, name="  New   name ")
        assert d.name == "New name"

    def test_unknown_field(self, team, deal):
        with pytest.raises(InvalidData, match="won_at"):
            update(team, deal, won_at=None)

    def test_simple_fields(self, team, deal):
        d = update(team, deal, value=Decimal("5"), currency="BRL")
        assert d.value == Decimal("5")
        with pytest.raises(InvalidData, match="negative"):
            update(team, deal, value=Decimal("-0.01"))
        with pytest.raises(InvalidData, match="currency"):
            update(team, deal, currency="EUR")
        with pytest.raises(InvalidData):
            update(team, deal, name="  ")

    def test_stage_changed_at_only_when_stage_changes(self, team, deal, pipe):
        stages = pipe[1]
        first = Deal.objects.get(pk=deal.pk).stage_changed_at
        update(team, deal, stage_id=stages[0].pk, name="same stage")
        assert Deal.objects.get(pk=deal.pk).stage_changed_at == first
        update(team, deal, value=Decimal("1"))
        assert Deal.objects.get(pk=deal.pk).stage_changed_at == first
        d = update(team, deal, stage_id=stages[1].pk)
        assert d.stage == stages[1]
        assert d.stage_changed_at > first

    def test_pipeline_change_needs_matching_stage(self, team, deal):
        other, other_stages = make_pipeline(team["owner"], "Other")
        with pytest.raises(InvalidData, match=r"The stage must belong to the pipeline."):
            update(team, deal, pipeline_id=other.pk)
        d = update(team, deal, pipeline_id=other.pk, stage_id=other_stages[1].pk)
        assert (d.pipeline, d.stage) == (other, other_stages[1])
        with pytest.raises(InvalidData, match=r"The stage must belong to the pipeline."):
            update(team, deal, stage_id=999999)
        with pytest.raises(InvalidData, match=r"Unknown pipeline."):
            update(team, deal, pipeline_id=999999, stage_id=other_stages[0].pk)

    def test_other_tenant_pipeline_and_stage(self, team, outsider, deal):
        o_pipe, o_stages = make_pipeline(outsider)
        with pytest.raises(InvalidData, match=r"Unknown pipeline."):
            update(team, deal, pipeline_id=o_pipe.pk, stage_id=o_stages[0].pk)
        with pytest.raises(InvalidData, match="The stage must belong"):
            update(team, deal, stage_id=o_stages[0].pk)

    def test_person_and_corporation_rules(self, team, outsider, deal, person, corporation):
        d = update(team, deal, corporation_id=corporation.pk)
        assert (d.person, d.corporation) == (person, corporation)
        d = update(team, deal, person_id=None)
        assert (d.person, d.corporation) == (None, corporation)
        with pytest.raises(InvalidData, match="needs a person or a corporation"):
            update(team, deal, corporation_id=None)
        d = update(team, deal, person_id=person.pk, corporation_id=None)
        assert (d.person, d.corporation) == (person, None)
        with pytest.raises(InvalidData, match="needs a person or a corporation"):
            update(team, deal, person_id=None)
        o_person = people_services.create_person(actor=outsider, name="Bob")
        o_corp = corp_services.create_corporation(actor=outsider, name="Globex SA")
        with pytest.raises(InvalidData, match=r"Unknown person."):
            update(team, deal, person_id=o_person.pk)
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            update(team, deal, corporation_id=o_corp.pk)

    def test_deleted_person_or_corporation_rejected(self, team, deal, corporation):
        corp_services.delete_corporation(actor=team["owner"], corporation_id=corporation.pk)
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            update(team, deal, corporation_id=corporation.pk)

    def test_owner(self, team, outsider, deal):
        assert update(team, deal, owner_id=team["member"].user_id).owner == team["member"].user
        assert update(team, deal, owner_id=None).owner is None
        with pytest.raises(InvalidData, match="Owner"):
            update(team, deal, owner_id=outsider.user_id)

    def test_tags(self, team, outsider, deal):
        tag = tag_services.create_tag(actor=team["owner"], name="Hot", entity="deal")
        assert list(update(team, deal, tag_ids=[tag.pk]).tags.all()) == [tag]
        assert list(update(team, deal, name="n").tags.all()) == [tag]  # untouched
        assert list(update(team, deal, tag_ids=[]).tags.all()) == []
        wrong = tag_services.create_tag(actor=team["owner"], name="W", entity="corporation")
        foreign = tag_services.create_tag(actor=outsider, name="F", entity="deal")
        for bad in (wrong, foreign):
            with pytest.raises(InvalidData, match="Unknown tag ids"):
                update(team, deal, tag_ids=[bad.pk])


class TestStatus:
    def test_win(self, team, deal):
        d = update(team, deal, status="won")
        assert d.status == DealStatus.WON
        assert d.won_at is not None
        assert d.won_at == d.closed_at
        assert (d.lost_at, d.lost_reason) == (None, "")

    def test_lose_with_and_without_reason(self, team, deal):
        d = update(team, deal, status="lost", lost_reason="  Too pricey ")
        assert d.status == DealStatus.LOST
        assert d.lost_at is not None
        assert d.lost_at == d.closed_at
        assert (d.won_at, d.lost_reason) == (None, "Too pricey")
        assert update(team, deal, status="lost").status == DealStatus.LOST  # no change

    def test_lost_note_with_lost_only_and_cleared_on_reopen(self, team, deal):
        for status in ("open", "won"):
            with pytest.raises(InvalidData, match="lost_note is only allowed"):
                update(team, deal, status=status, lost_note="x")
        d = update(team, deal, status="lost", lost_note="  Went with X ")
        assert d.lost_note == "Went with X"
        assert update(team, deal, lost_note="later").lost_note == "later"
        assert update(team, deal, status="open").lost_note == ""

    def test_same_status_keeps_dates(self, team, deal):
        d = update(team, deal, status="won")
        again = update(team, deal, status="won", name="renamed")
        assert (again.won_at, again.closed_at) == (d.won_at, d.closed_at)

    def test_lost_reason_update_on_lost_deal(self, team, deal):
        d = update(team, deal, status="lost", lost_reason="a")
        d2 = update(team, deal, lost_reason="b")
        assert d2.lost_reason == "b"
        assert (d2.lost_at, d2.closed_at) == (d.lost_at, d.closed_at)

    def test_won_to_lost_and_back(self, team, deal):
        update(team, deal, status="won")
        d = update(team, deal, status="lost", lost_reason="changed mind")
        assert d.won_at is None
        assert d.lost_at == d.closed_at is not None
        assert d.lost_reason == "changed mind"
        d = update(team, deal, status="won")
        assert (d.lost_at, d.lost_reason) == (None, "")
        assert d.won_at == d.closed_at is not None

    def test_reopen_clears_everything(self, team, deal):
        update(team, deal, status="lost", lost_reason="x")
        d = update(team, deal, status="open")
        assert d.status == DealStatus.OPEN
        assert (d.won_at, d.lost_at, d.closed_at, d.lost_reason) == (None, None, None, "")

    def test_lost_reason_only_for_lost(self, team, deal):
        with pytest.raises(InvalidData, match="only allowed for lost deals"):
            update(team, deal, lost_reason="x")
        with pytest.raises(InvalidData, match="only allowed for lost deals"):
            update(team, deal, status="won", lost_reason="x")
        update(team, deal, status="lost", lost_reason="x")
        with pytest.raises(InvalidData, match="only allowed for lost deals"):
            update(team, deal, status="open", lost_reason="x")

    def test_other_reason_needs_a_detail_in_sentence_case(self, team, deal):
        with pytest.raises(InvalidData, match="Describe the reason"):
            update(team, deal, status="lost", lost_reason="Outro")
        typed = "  NÃO   quis COMPRAR "
        d = update(team, deal, status="lost", lost_reason="outros", lost_reason_detail=typed)
        assert (d.lost_reason, d.lost_reason_detail) == ("outros", "Não quis comprar")
        assert update(team, deal, lost_note="x").lost_reason_detail == "Não quis comprar"
        with pytest.raises(InvalidData, match="Describe the reason"):
            update(team, deal, lost_reason_detail="  ")
        assert update(team, deal, lost_reason="Preço").lost_reason_detail == ""  # stale one dropped
        with pytest.raises(InvalidData, match="only allowed when the reason is Other"):
            update(team, deal, lost_reason_detail="x")
        update(team, deal, lost_reason="Outro", lost_reason_detail="x")
        assert update(team, deal, status="open").lost_reason_detail == ""

    def test_lost_reason_detail_only_for_lost(self, team, deal):
        with pytest.raises(InvalidData, match="lost_reason_detail is only allowed for lost deals"):
            update(team, deal, lost_reason_detail="x")

    def test_invalid_status(self, team, deal):
        with pytest.raises(InvalidData, match="Invalid status"):
            update(team, deal, status="paused")


class TestRestore:
    def test_soft_delete_and_restore(self, team, deal):
        services.delete_deal(actor=team["owner"], deal_id=deal.pk)
        d = Deal.all_objects.get(pk=deal.pk)
        services.restore_deal(d)
        assert Deal.objects.filter(pk=deal.pk).exists()

    def test_staff_soft_delete(self, deal):
        services.soft_delete_deal(deal)
        assert not Deal.objects.exists()

    def test_pipeline_or_stage_deleted(self, team, deal, pipe):
        pipeline = pipe[0]
        make_pipeline(team["owner"], "Spare")
        services.delete_deal(actor=team["owner"], deal_id=deal.pk)
        d = Deal.all_objects.get(pk=deal.pk)
        pipeline_services.soft_delete_pipeline(pipeline)
        with pytest.raises(Conflict, match=r"Restore the pipeline and stage first."):
            services.restore_deal(d)
        pipeline_services.restore_pipeline(pipeline)
        services.restore_deal(d)

    def test_stage_deleted_only(self, team, deal, pipe):
        stages = pipe[1]
        services.delete_deal(actor=team["owner"], deal_id=deal.pk)
        d = Deal.all_objects.get(pk=deal.pk)
        pipeline_services.soft_delete_stage(stages[0])
        with pytest.raises(Conflict, match=r"Restore the pipeline and stage first."):
            services.restore_deal(d)

    def test_person_or_corporation_must_be_alive(self, team, pipe, person, corporation):
        d = services.create_deal(
            actor=team["owner"], name="x", pipeline_id=pipe[0].pk, stage_id=pipe[1][0].pk,
            person_id=person.pk, corporation_id=corporation.pk,
        )  # fmt: skip
        services.delete_deal(actor=team["owner"], deal_id=d.pk)
        d = Deal.all_objects.get(pk=d.pk)
        people_services.delete_person(actor=team["owner"], person_id=person.pk)
        services.restore_deal(d)  # the corporation is still alive
        services.delete_deal(actor=team["owner"], deal_id=d.pk)
        corp_services.delete_corporation(actor=team["owner"], corporation_id=corporation.pk)
        with pytest.raises(Conflict, match=r"Restore the person or corporation first."):
            services.restore_deal(Deal.all_objects.get(pk=d.pk))

    def test_corporation_only_deal_with_deleted_corporation(self, team, pipe, corporation):
        d = services.create_deal(
            actor=team["owner"], name="x", pipeline_id=pipe[0].pk, stage_id=pipe[1][0].pk,
            corporation_id=corporation.pk,
        )  # fmt: skip
        services.delete_deal(actor=team["owner"], deal_id=d.pk)
        corp_services.delete_corporation(actor=team["owner"], corporation_id=corporation.pk)
        with pytest.raises(Conflict, match=r"Restore the person or corporation first."):
            services.restore_deal(Deal.all_objects.get(pk=d.pk))


class TestSummarize:
    def test_groups_per_stage_with_filters_and_tenant_isolation(self, team, pipe, deal, outsider):
        from django.db.models import Q

        pipeline, stages = pipe
        services.create_deal(
            actor=team["owner"],
            name="Second",
            value=Decimal("10"),
            pipeline_id=pipeline.pk,
            stage_id=stages[0].pk,
            person_id=deal.person_id,
        )
        assert services.summarize_deals(team["member"]) == [
            {"stage_id": stages[0].pk, "count": 2, "total_value": Decimal("10.00")}
        ]
        assert services.summarize_deals(team["owner"], filters=Q(name="Second")) == [
            {"stage_id": stages[0].pk, "count": 1, "total_value": Decimal("10.00")}
        ]
        assert services.summarize_deals(outsider) == []


# ---------- the deal's contacts follow its owner ----------


def owners(*records):
    return [type(r).all_objects.get(pk=r.pk).owner_id for r in records]


def test_new_owner_takes_the_person_and_corporation(team, deal, person, corporation):
    member, admin = team["member"].user_id, team["admin"].user_id
    update(team, deal, corporation_id=corporation.pk)

    update(team, deal, owner_id=member)
    assert owners(person, corporation) == [member, member]

    # Always, even when a contact belonged to someone else.
    people_services.update_person(actor=team["owner"], person_id=person.pk, owner_id=admin)
    update(team, deal, owner_id=team["owner"].user_id)
    assert owners(person, corporation) == [team["owner"].user_id] * 2


def test_contacts_stay_when_the_owner_is_unchanged_or_cleared(team, deal, person):
    admin = team["admin"].user_id
    people_services.update_person(actor=team["owner"], person_id=person.pk, owner_id=admin)

    update(team, deal, owner_id=deal.owner_id, name="Same owner")
    assert owners(person) == [admin]
    update(team, deal, owner_id=None)
    assert owners(person) == [admin]


# ---------- stage history (pghistory) ----------

backfill = importlib.import_module("app.deals.migrations.0003_backfill_stage_events")


def events(deal):
    return apps.get_model("deals", "DealStageEvent").objects.filter(pgh_obj=deal).order_by("pgh_id")


def test_creating_and_moving_record_the_stage_and_who(team, deal, pipe):
    pipeline, (new, won) = pipe
    member = team["member"]

    services.update_deal(actor=member, deal_id=deal.pk, name="Renamed", value=Decimal("10"))
    services.update_deal(actor=member, deal_id=deal.pk, stage_id=won.pk)
    services.update_deal(actor=team["owner"], deal_id=deal.pk, stage_id=new.pk)

    rows = [(e.pgh_label, e.stage_id, e.pipeline_id) for e in events(deal)]
    assert rows == [
        ("created", new.pk, pipeline.pk),
        ("moved", won.pk, pipeline.pk),
        ("moved", new.pk, pipeline.pk),
    ]
    users = [Context.objects.get(pk=e.pgh_context_id).metadata["user"] for e in events(deal)]
    assert users == [team["owner"].user_id, member.user_id, team["owner"].user_id]


def test_counter_updates_are_not_moves(deal):
    Deal.objects.filter(pk=deal.pk).update(activities_count=3)
    assert events(deal).count() == 1


def test_stage_history_lists_entries_oldest_first(team, deal, pipe):
    _, (new, won) = pipe
    services.update_deal(actor=team["owner"], deal_id=deal.pk, stage_id=won.pk)

    history = list(services.stage_history(team["member"], deal.pk))

    assert [e.stage_id for e in history] == [new.pk, won.pk]
    assert history[0].pgh_created_at <= history[1].pgh_created_at


def test_stage_history_of_another_tenant_is_not_found(outsider, deal):
    with pytest.raises(NotFound):
        services.stage_history(outsider, deal.pk)


def test_backfill_gives_old_deals_their_current_stage(team, deal, pipe):
    pipeline, (new, _) = pipe
    events(deal).delete()
    Deal.objects.filter(pk=deal.pk).update(stage_changed_at=None)

    with connection.cursor() as cursor:
        cursor.execute(backfill.BACKFILL)
        cursor.execute(backfill.BACKFILL)  # deals that have events are skipped

    (event,) = events(deal)
    assert (event.pgh_label, event.stage_id, event.pipeline_id) == ("created", new.pk, pipeline.pk)
    assert event.pgh_created_at == Deal.objects.get(pk=deal.pk).created_at
