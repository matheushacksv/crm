import pytest

from app.companies.models import Company, Role
from app.corporations import services as corp_services
from app.corporations.models import Corporation
from app.deals import services
from app.deals.models import DealStatus
from app.people import services as people_services
from app.people.models import Person
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def actor(team):
    return team["owner"]


@pytest.fixture
def pipe(actor):
    pipeline = pipeline_services.create_pipeline(actor=actor, name="Sales", stages=["New", "End"])
    return pipeline, list(pipeline.stages.all())


@pytest.fixture
def person(actor):
    return people_services.create_person(actor=actor, name="Ann")


@pytest.fixture
def corporation(actor):
    return corp_services.create_corporation(actor=actor, name="Acme SA")


@pytest.fixture
def new_deal(actor, pipe):
    pipeline, stages = pipe

    def make(**links):
        return services.create_deal(
            actor=actor, name="d", pipeline_id=pipeline.pk, stage_id=stages[0].pk, **links
        )

    return make


def counts(obj):
    obj = type(obj).all_objects.get(pk=obj.pk)
    return (
        obj.open_deals_count,
        obj.won_deals_count,
        obj.lost_deals_count,
        obj.closed_deals_count,
    )


def test_create_counts_open(new_deal, person, corporation):
    new_deal(person_id=person.pk, corporation_id=corporation.pk)
    assert counts(person) == (1, 0, 0, 0)
    assert counts(corporation) == (1, 0, 0, 0)


def test_status_changes_move_counts(actor, new_deal, person, corporation):
    deal = new_deal(person_id=person.pk, corporation_id=corporation.pk)
    new_deal(person_id=person.pk)
    services.update_deal(actor=actor, deal_id=deal.pk, status=DealStatus.WON)
    assert counts(person) == (1, 1, 0, 1)
    assert counts(corporation) == (0, 1, 0, 1)
    services.update_deal(actor=actor, deal_id=deal.pk, status=DealStatus.LOST)
    assert counts(person) == (1, 0, 1, 1)
    services.update_deal(actor=actor, deal_id=deal.pk, status=DealStatus.OPEN)
    assert counts(person) == (2, 0, 0, 0)
    assert counts(corporation) == (1, 0, 0, 0)


def test_changing_links_moves_counts(actor, new_deal, person, corporation):
    other_person = people_services.create_person(actor=actor, name="Bob")
    other_corp = corp_services.create_corporation(actor=actor, name="Globex SA")
    deal = new_deal(person_id=person.pk, corporation_id=corporation.pk)
    services.update_deal(
        actor=actor, deal_id=deal.pk, person_id=other_person.pk, corporation_id=other_corp.pk
    )
    assert counts(person) == (0, 0, 0, 0)
    assert counts(corporation) == (0, 0, 0, 0)
    assert counts(other_person) == (1, 0, 0, 0)
    assert counts(other_corp) == (1, 0, 0, 0)


def test_unlinking_person_keeps_corporation(actor, new_deal, person, corporation):
    deal = new_deal(person_id=person.pk, corporation_id=corporation.pk)
    services.update_deal(actor=actor, deal_id=deal.pk, person_id=None)
    assert counts(person) == (0, 0, 0, 0)
    assert counts(corporation) == (1, 0, 0, 0)


def test_soft_delete_and_restore(actor, new_deal, person, corporation):
    deal = new_deal(person_id=person.pk, corporation_id=corporation.pk)
    services.delete_deal(actor=actor, deal_id=deal.pk)
    assert counts(person) == (0, 0, 0, 0)
    assert counts(corporation) == (0, 0, 0, 0)
    services.restore_deal(type(deal).all_objects.get(pk=deal.pk))
    assert counts(person) == (1, 0, 0, 0)
    assert counts(corporation) == (1, 0, 0, 0)


def test_other_records_and_companies_do_not_leak(
    actor, new_deal, person, make_user, make_membership
):
    other = people_services.create_person(actor=actor, name="Bob")
    globex = make_membership(
        make_user("out@example.com"), Company.objects.create(name="G"), Role.OWNER
    )
    stranger = people_services.create_person(actor=globex, name="Eve")
    new_deal(person_id=person.pk)
    assert counts(other) == (0, 0, 0, 0)
    assert counts(stranger) == (0, 0, 0, 0)


def test_soft_deleted_person_is_still_refreshed(actor, new_deal, person):
    deal = new_deal(person_id=person.pk)
    people_services.delete_person(actor=actor, person_id=person.pk)
    services.update_deal(actor=actor, deal_id=deal.pk, status=DealStatus.WON)
    assert counts(person) == (0, 1, 0, 1)


def test_corporation_delete_keeps_person_with_open_deal(actor, new_deal, corporation):
    with_deal = people_services.create_person(actor=actor, name="A", corporation_id=corporation.pk)
    without = people_services.create_person(actor=actor, name="B", corporation_id=corporation.pk)
    new_deal(person_id=with_deal.pk)
    corp_services.delete_corporation(actor=actor, corporation_id=corporation.pk)
    kept = Person.objects.get(pk=with_deal.pk)
    assert kept.corporation_id is None
    assert not Person.objects.filter(pk=without.pk).exists()
    assert Corporation.objects.filter(pk=corporation.pk).count() == 0


def test_corporation_delete_removes_people_once_deal_is_won(actor, new_deal, corporation):
    p1 = people_services.create_person(actor=actor, name="A", corporation_id=corporation.pk)
    p2 = people_services.create_person(actor=actor, name="B", corporation_id=corporation.pk)
    deal = new_deal(person_id=p1.pk)
    services.update_deal(actor=actor, deal_id=deal.pk, status=DealStatus.WON)
    corp_services.delete_corporation(actor=actor, corporation_id=corporation.pk)
    assert not Person.objects.filter(pk__in=[p1.pk, p2.pk]).exists()
