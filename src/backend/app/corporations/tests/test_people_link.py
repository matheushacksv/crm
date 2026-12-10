"""Person -> Corporation link: people_count and the delete/restore rule."""

import pytest
from django.contrib import admin
from django.urls import reverse

from app.common.exceptions import Conflict, InvalidData
from app.companies.models import Company, Role
from app.corporations import services
from app.corporations.admin import CorporationAdmin
from app.corporations.models import Corporation
from app.people import services as people
from app.people.models import Person, PersonEmail, PersonPhone

pytestmark = pytest.mark.django_db

CPF = "529.982.247-25"


@pytest.fixture
def owner(team):
    return team["owner"]


@pytest.fixture
def corp(owner) -> Corporation:
    return services.create_corporation(actor=owner, name="Acme")


def make_person(actor, corp, name, **kwargs) -> Person:
    return people.create_person(actor=actor, name=name, corporation_id=corp.pk, **kwargs)


class TestLink:
    def test_link_and_unlink(self, owner, corp):
        person = make_person(owner, corp, "Ana")
        assert person.corporation == corp
        person = people.update_person(actor=owner, person_id=person.pk, corporation_id=None)
        assert person.corporation is None
        person = people.update_person(actor=owner, person_id=person.pk, corporation_id=corp.pk)
        assert person.corporation == corp

    def test_unknown_corporation(self, owner):
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            people.create_person(actor=owner, name="Ana", corporation_id=999999)
        person = people.create_person(actor=owner, name="Ana")
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            people.update_person(actor=owner, person_id=person.pk, corporation_id=999999)

    def test_other_tenant_corporation(self, owner, make_user, make_membership):
        globex = Company.objects.create(name="Globex")
        other = make_membership(make_user("g@example.com"), globex, Role.OWNER)
        foreign = services.create_corporation(actor=other, name="Secret")
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            people.create_person(actor=owner, name="Ana", corporation_id=foreign.pk)

    def test_deleted_corporation(self, owner, corp):
        services.delete_corporation(actor=owner, corporation_id=corp.pk)
        with pytest.raises(InvalidData, match=r"Unknown corporation."):
            people.create_person(actor=owner, name="Ana", corporation_id=corp.pk)

    def test_restore_person_unlinks_deleted_corporation(self, owner, corp):
        person = make_person(owner, corp, "Ana")
        people.delete_person(actor=owner, person_id=person.pk)
        Corporation.all_objects.filter(pk=corp.pk).update(deleted_at=person.updated_at)
        people.restore_person(Person.all_objects.get(pk=person.pk))
        restored = Person.objects.get(pk=person.pk)
        assert restored.corporation_id is None

    def test_restore_person_keeps_alive_corporation(self, owner, corp):
        person = make_person(owner, corp, "Ana")
        people.delete_person(actor=owner, person_id=person.pk)
        people.restore_person(Person.all_objects.get(pk=person.pk))
        assert Person.objects.get(pk=person.pk).corporation_id == corp.pk


class TestPeopleCount:
    def test_counts_only_alive_linked_people(self, owner, corp):
        other = services.create_corporation(actor=owner, name="Other")
        make_person(owner, corp, "A")
        make_person(owner, corp, "B")
        gone = make_person(owner, corp, "C")
        make_person(owner, other, "D")
        people.delete_person(actor=owner, person_id=gone.pk)
        assert services.get_corporation(owner, corp.pk).people_count == 2
        counts = {c.name: c.people_count for c in services.list_corporations(owner)}
        assert counts == {"Acme": 2, "Other": 1}

    def test_count_survives_search_joins_and_distinct(self, owner, corp):
        c = services.update_corporation(
            actor=owner,
            corporation_id=corp.pk,
            phones=[{"number": "11999990001"}, {"number": "11999990002"}],
        )
        for name in "ABC":
            make_person(owner, c, name)
        from django.db.models import Q

        found = list(services.list_corporations(owner, filters=Q(phones__number__icontains="9999")))
        assert [(x.pk, x.people_count) for x in found] == [(corp.pk, 3)]


class TestDeleteRule:
    def test_mixed_people(self, owner, corp):
        other = services.create_corporation(actor=owner, name="Other")
        busy = make_person(owner, corp, "Busy")
        Person.objects.filter(pk=busy.pk).update(open_deals_count=1)
        a = make_person(
            owner, corp, "A", phones=[{"number": "11999990001"}], emails=[{"email": "a@x.com"}]
        )
        b = make_person(owner, corp, "B")
        bystander = make_person(owner, other, "Bystander")

        services.delete_corporation(actor=owner, corporation_id=corp.pk)

        busy = Person.objects.get(pk=busy.pk)
        assert busy.corporation_id is None
        a, b = Person.all_objects.get(pk=a.pk), Person.all_objects.get(pk=b.pk)
        gone = Corporation.all_objects.get(pk=corp.pk)
        assert a.deleted_at == b.deleted_at == gone.deleted_at is not None
        assert busy.updated_at == gone.updated_at
        assert not PersonPhone.objects.filter(is_alive=True).exists()
        assert not PersonEmail.objects.filter(is_alive=True).exists()
        bystander = Person.objects.get(pk=bystander.pk)
        assert bystander.corporation_id == other.pk

    def test_restore_brings_back_only_people_deleted_together(self, owner, corp):
        earlier = make_person(owner, corp, "Earlier")
        people.delete_person(actor=owner, person_id=earlier.pk)
        a = make_person(owner, corp, "A", phones=[{"number": "11999990001"}])
        b = make_person(owner, corp, "B")
        services.delete_corporation(actor=owner, corporation_id=corp.pk)

        services.restore_corporation(Corporation.all_objects.get(pk=corp.pk))

        assert {p.pk for p in Person.objects.filter(corporation=corp)} == {a.pk, b.pk}
        assert Person.all_objects.get(pk=earlier.pk).deleted_at is not None
        assert PersonPhone.objects.get().is_alive
        assert services.get_corporation(owner, corp.pk).people_count == 2

    def test_restore_conflict_rolls_back(self, owner, corp):
        a = make_person(owner, corp, "A", cpf=CPF)
        make_person(owner, corp, "B")
        services.delete_corporation(actor=owner, corporation_id=corp.pk)
        people.create_person(actor=owner, name="Squatter", cpf=CPF)

        with pytest.raises(Conflict, match="Cannot restore person 'A'"):
            services.restore_corporation(Corporation.all_objects.get(pk=corp.pk))

        assert Corporation.all_objects.get(pk=corp.pk).deleted_at is not None
        assert Person.objects.filter(corporation=corp).count() == 0
        assert Person.all_objects.get(pk=a.pk).deleted_at is not None


class TestAdmin:
    def test_people_count_column(self, admin_client, owner, corp):
        make_person(owner, corp, "A")
        response = admin_client.get(reverse("admin:corporations_corporation_changelist"))
        assert response.status_code == 200
        (row,) = response.context["cl"].result_list
        ma = CorporationAdmin(Corporation, admin.site)
        assert ma.people_count(row) == 1

    def test_person_page_shows_corporation(self, admin_client, owner, corp):
        person = make_person(owner, corp, "A")
        page = admin_client.get(reverse("admin:people_person_change", args=[person.pk]))
        assert page.status_code == 200
        assert "Acme" in page.content.decode()
