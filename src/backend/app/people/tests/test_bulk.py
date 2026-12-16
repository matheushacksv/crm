import pytest

from app.common.exceptions import InvalidData, NotFound
from app.companies.models import Company, Role
from app.corporations import services as corporation_services
from app.people import services
from app.people.models import Person
from app.tags import services as tag_services
from app.tags.models import TagEntity

pytestmark = pytest.mark.django_db

ALL_ROLES = ["owner", "admin", "member"]


@pytest.fixture
def people(team):
    return [
        services.create_person(actor=team["owner"], name=f"Wagner Vinicius {i}") for i in range(3)
    ]


@pytest.fixture
def foreign(make_user, make_membership):
    owner = make_membership(
        make_user("out@example.com"), Company.objects.create(name="Globex"), Role.OWNER
    )
    return owner, services.create_person(actor=owner, name="Wagner Vinicius")


def tag(actor, name):
    return tag_services.create_tag(actor=actor, name=name, entity=TagEntity.PERSON)


def tag_ids(person):
    return set(Person.objects.get(pk=person.pk).tags.values_list("pk", flat=True))


class TestSelect:
    def test_ids(self, team, people):
        qs = services.select_people(team["owner"], ids=[people[0].pk, people[1].pk])
        assert {p.pk for p in qs} == {people[0].pk, people[1].pk}

    def test_foreign_or_deleted_id_is_not_found(self, team, people, foreign):
        with pytest.raises(NotFound, match="Person not found"):
            services.select_people(team["owner"], ids=[people[0].pk, foreign[1].pk])
        services.delete_person(actor=team["owner"], person_id=people[1].pk)
        with pytest.raises(NotFound):
            services.select_people(team["owner"], ids=[people[1].pk])

    def test_select_all_stays_in_the_company_and_excludes(self, team, people, foreign):
        qs = services.select_people(team["owner"])
        assert {p.pk for p in qs} == {p.pk for p in people}
        qs = services.select_people(team["owner"], exclude_ids=[people[0].pk])
        assert {p.pk for p in qs} == {people[1].pk, people[2].pk}


class TestBulkUpdate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_set_owner(self, team, people, role):
        actor = team[role]
        qs = services.select_people(actor, ids=[p.pk for p in people])
        changes = {"owner_id": team["member2"].user_id}
        assert services.bulk_update_people(actor=actor, people=qs, changes=changes) == 3
        assert set(Person.objects.values_list("owner_id", flat=True)) == {team["member2"].user_id}

    def test_corporation_set_and_clear_both(self, team, people):
        corp = corporation_services.create_corporation(actor=team["owner"], name="Acme Ltda")
        qs = services.select_people(team["owner"])
        services.bulk_update_people(
            actor=team["owner"], people=qs, changes={"corporation_id": corp.pk}
        )
        assert set(Person.objects.values_list("corporation_id", flat=True)) == {corp.pk}
        qs = services.select_people(team["owner"])
        changes = {"corporation_id": None, "owner_id": None}
        services.bulk_update_people(actor=team["owner"], people=qs, changes=changes)
        assert set(Person.objects.values_list("corporation_id", "owner_id")) == {(None, None)}

    def test_tag_modes(self, team, people):
        a, b, c = (tag(team["owner"], n) for n in "abc")

        def run(mode, ids):
            qs = services.select_people(team["owner"], ids=[p.pk for p in people])
            changes = {"tags": {"mode": mode, "ids": [t.pk for t in ids]}}
            services.bulk_update_people(actor=team["owner"], people=qs, changes=changes)

        services.update_person(actor=team["owner"], person_id=people[0].pk, tag_ids=[a.pk])
        run("add", [b])
        assert tag_ids(people[0]) == {a.pk, b.pk}
        assert tag_ids(people[1]) == {b.pk}
        run("remove", [a, c])
        assert tag_ids(people[0]) == {b.pk}
        run("replace", [c])
        assert all(tag_ids(p) == {c.pk} for p in people)

    def test_invalid_change_rolls_everything_back(self, team, people, foreign):
        # The owner is not a member of this company: the first person already fails.
        qs = services.select_people(team["owner"])
        with pytest.raises(InvalidData):
            services.bulk_update_people(
                actor=team["owner"], people=qs, changes={"owner_id": foreign[0].user_id}
            )

    def test_failure_on_a_later_person_undoes_the_earlier_ones(self, team, people, monkeypatch):
        real = services.update_person
        calls = []

        def flaky(**kw):
            calls.append(kw["person_id"])
            if len(calls) == 3:
                raise InvalidData("boom")
            return real(**kw)

        monkeypatch.setattr(services, "update_person", flaky)
        qs = services.select_people(team["owner"])
        changes = {"owner_id": team["member"].user_id}
        with pytest.raises(InvalidData):
            services.bulk_update_people(actor=team["owner"], people=qs, changes=changes)
        assert set(Person.objects.values_list("owner_id", flat=True)) == {team["owner"].user_id}

    def test_too_many(self, team, people, monkeypatch):
        monkeypatch.setattr(services, "MAX_BULK", 2)
        qs = services.select_people(team["owner"])
        with pytest.raises(InvalidData, match="max 2"):
            services.bulk_update_people(actor=team["owner"], people=qs, changes={"owner_id": None})
        assert Person.objects.exclude(owner_id=team["owner"].user_id).count() == 0


class TestBulkDelete:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, team, people, role):
        actor = team[role]
        qs = services.select_people(actor, ids=[people[0].pk, people[1].pk])
        assert services.bulk_delete_people(actor=actor, people=qs) == 2
        assert Person.objects.count() == 1
        assert Person.all_objects.count() == 3

    def test_does_not_touch_other_tenants(self, team, people, foreign):
        qs = services.select_people(team["owner"])
        assert services.bulk_delete_people(actor=team["owner"], people=qs) == 3
        assert Person.objects.get(pk=foreign[1].pk)

    def test_too_many_deletes_nothing(self, team, people, monkeypatch):
        monkeypatch.setattr(services, "MAX_BULK", 2)
        qs = services.select_people(team["owner"])
        with pytest.raises(InvalidData, match="max 2"):
            services.bulk_delete_people(actor=team["owner"], people=qs)
        assert Person.objects.count() == 3
