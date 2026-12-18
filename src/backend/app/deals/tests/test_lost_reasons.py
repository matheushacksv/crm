import importlib

import pytest
from django.apps import apps

from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies import services as company_services
from app.companies.models import Company, Role
from app.deals import services
from app.deals.models import Deal, LostReason
from app.people.models import Person
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db

migration = importlib.import_module(
    "app.deals.migrations.0005_default_lost_reasons_for_existing_companies"
)


def names(company):
    return [r.name for r in LostReason.objects.filter(company=company)]


def test_defaults_are_created_in_order(company):
    created = services.create_default_lost_reasons(company)
    assert [r.name for r in created] == list(services.DEFAULT_LOST_REASONS)
    assert [r.position for r in created] == list(range(8))
    assert names(company)[0] == "Preço"
    assert names(company)[-1] == "Outro"


def test_new_company_gets_the_defaults(user):
    company = company_services.create_company(owner=user, name="Fresh").company
    assert names(company) == list(services.DEFAULT_LOST_REASONS)


def test_list_is_tenant_scoped_and_ordered(team, make_user, make_membership):
    services.create_default_lost_reasons(team["owner"].company)
    globex = Company.objects.create(name="Globex")
    other = make_membership(make_user("g@example.com"), globex, Role.OWNER)
    LostReason.objects.create(company=globex, name="Theirs")
    mine = [r.name for r in services.list_lost_reasons(team["member"])]
    assert mine == list(services.DEFAULT_LOST_REASONS)
    assert [r.name for r in services.list_lost_reasons(other)] == ["Theirs"]


def test_frozen_names_match_the_service():
    assert migration.REASONS == services.DEFAULT_LOST_REASONS


def test_migration_seeds_only_companies_without_reasons(company):
    seeded = Company.objects.create(name="Has one")
    LostReason.objects.create(company=seeded, name="Mine")
    migration.seed_default_reasons(apps, None)
    assert names(company) == list(migration.REASONS)
    assert names(seeded) == ["Mine"]
    migration.seed_default_reasons(apps, None)  # idempotent
    assert len(names(company)) == len(migration.REASONS)


# --- management -------------------------------------------------------------


@pytest.fixture
def seeded(team):
    services.create_default_lost_reasons(team["owner"].company)
    return team


def listed(actor):
    return [r.name for r in services.list_lost_reasons(actor)]


def by_name(company, name):
    return LostReason.objects.get(company=company, name=name)


@pytest.mark.parametrize(("role", "allowed"), [("owner", True), ("admin", True), ("member", False)])
def test_write_permissions(seeded, role, allowed):
    actor = seeded[role]
    reason = by_name(actor.company, "Preço")
    calls = [
        lambda: services.create_lost_reason(actor=actor, name="Novo"),
        lambda: services.update_lost_reason(actor=actor, reason_id=reason.pk, name="Caro"),
        lambda: services.reorder_lost_reasons(
            actor=actor, reason_ids=[r.pk for r in services.list_lost_reasons(actor)]
        ),
        lambda: services.delete_lost_reason(actor=actor, reason_id=reason.pk),
    ]
    for call in calls:
        if allowed:
            call()
        else:
            with pytest.raises(NotAllowed):
                call()


def test_create_normalizes_and_appends_before_outro(seeded):
    owner = seeded["owner"]
    reason = services.create_lost_reason(actor=owner, name="  NÃO  quis ")
    assert reason.name == "Não quis"
    assert reason.owner == owner.user
    assert listed(owner)[-2:] == ["Não quis", "Outro"]


def test_create_rejects_blank_duplicate_and_outro(seeded):
    owner = seeded["owner"]
    with pytest.raises(InvalidData):
        services.create_lost_reason(actor=owner, name="   ")
    with pytest.raises(Conflict):
        services.create_lost_reason(actor=owner, name="PREÇO")
    for name in ("OUTROS", "outro"):
        with pytest.raises(InvalidData):
            services.create_lost_reason(actor=owner, name=name)


def test_rename_rewrites_deals_of_the_company_only(seeded, make_user, make_membership):
    owner = seeded["owner"]
    company = owner.company
    pipeline = pipeline_services.create_default_pipeline(company)
    person = Person.objects.create(company=company, name="Wagner Vinicius")
    kw = {"pipeline": pipeline, "stage": pipeline.stages.first(), "person": person}
    mine = Deal.objects.create(company=company, name="A", lost_reason="Preço", **kw)
    gone = Deal.objects.create(company=company, name="B", lost_reason="Preço", **kw)
    gone.soft_delete()
    other_reason = Deal.objects.create(company=company, name="C", lost_reason="Outro", **kw)
    globex = Company.objects.create(name="Globex")
    other_owner = make_membership(make_user("g@example.com"), globex, Role.OWNER)
    g_pipe = pipeline_services.create_default_pipeline(globex)
    g_person = Person.objects.create(company=globex, name="Wagner Vinicius")
    theirs = Deal.objects.create(
        company=globex,
        name="D",
        lost_reason="Preço",
        pipeline=g_pipe,
        stage=g_pipe.stages.first(),
        person=g_person,
    )
    reason = by_name(company, "Preço")
    updated = services.update_lost_reason(actor=owner, reason_id=reason.pk, name=" caro DEMAIS ")
    assert updated.name == "Caro demais"
    for deal, expected in ((mine, "Caro demais"), (other_reason, "Outro"), (theirs, "Preço")):
        deal.refresh_from_db()
        assert deal.lost_reason == expected
    assert Deal.all_objects.get(pk=gone.pk).lost_reason == "Caro demais"
    with pytest.raises(NotFound):
        services.update_lost_reason(actor=other_owner, reason_id=reason.pk, name="X")


def test_rename_same_name_is_a_noop_and_duplicates_conflict(seeded):
    owner = seeded["owner"]
    reason = by_name(owner.company, "Preço")
    assert (
        services.update_lost_reason(actor=owner, reason_id=reason.pk, name="PREÇO").name == "Preço"
    )
    with pytest.raises(Conflict):
        services.update_lost_reason(
            actor=owner, reason_id=reason.pk, name=services.DEFAULT_LOST_REASONS[1].upper()
        )
    with pytest.raises(InvalidData):
        services.update_lost_reason(actor=owner, reason_id=reason.pk, name="Outros")


def test_outro_is_fixed(seeded):
    owner = seeded["owner"]
    outro = by_name(owner.company, "Outro")
    with pytest.raises(InvalidData):
        services.update_lost_reason(actor=owner, reason_id=outro.pk, name="Algo")
    with pytest.raises(InvalidData):
        services.delete_lost_reason(actor=owner, reason_id=outro.pk)


def test_reorder_keeps_outro_last_and_validates_the_set(seeded):
    owner = seeded["owner"]
    ids = [r.pk for r in services.list_lost_reasons(owner)]
    result = services.reorder_lost_reasons(actor=owner, reason_ids=ids[::-1])
    assert result[-1].name == "Outro"
    assert [r.pk for r in result[:-1]] == ids[-2::-1]
    assert [r.position for r in LostReason.objects.order_by("position")] == list(range(len(ids)))
    for bad in (ids[:-1], ids + ids[:1], [*ids[:-1], 0]):
        with pytest.raises(InvalidData):
            services.reorder_lost_reasons(actor=owner, reason_ids=bad)


def test_delete_renumbers_and_keeps_deal_text(seeded):
    owner = seeded["owner"]
    company = owner.company
    pipeline = pipeline_services.create_default_pipeline(company)
    person = Person.objects.create(company=company, name="Wagner Vinicius")
    deal = Deal.objects.create(
        company=company,
        name="A",
        lost_reason="Preço",
        pipeline=pipeline,
        stage=pipeline.stages.first(),
        person=person,
    )
    reason = by_name(company, "Preço")
    services.delete_lost_reason(actor=owner, reason_id=reason.pk)
    assert "Preço" not in listed(owner)
    assert [r.position for r in LostReason.objects.order_by("position")] == list(range(7))
    deal.refresh_from_db()
    assert deal.lost_reason == "Preço"
    with pytest.raises(NotFound):
        services.delete_lost_reason(actor=owner, reason_id=reason.pk)
