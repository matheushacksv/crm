import pytest

from app.common.exceptions import InvalidData, NotFound
from app.companies.models import Company, Role
from app.corporations import services
from app.corporations.models import Corporation
from app.people import services as people_services
from app.people.models import Person
from app.tags import services as tag_services
from app.tags.models import TagEntity

pytestmark = pytest.mark.django_db

ALL_ROLES = ["owner", "admin", "member"]


@pytest.fixture
def corps(team):
    return [
        services.create_corporation(actor=team["owner"], name=f"Wagner Vinicius Ltda {i}")
        for i in range(3)
    ]


@pytest.fixture
def foreign(make_user, make_membership):
    owner = make_membership(
        make_user("out@example.com"), Company.objects.create(name="Globex"), Role.OWNER
    )
    return owner, services.create_corporation(actor=owner, name="Wagner Vinicius Ltda")


def tag(actor, name):
    return tag_services.create_tag(actor=actor, name=name, entity=TagEntity.CORPORATION)


def tag_ids(corp):
    return set(Corporation.objects.get(pk=corp.pk).tags.values_list("pk", flat=True))


class TestSelect:
    def test_ids(self, team, corps):
        qs = services.select_corporations(team["owner"], ids=[corps[0].pk, corps[1].pk])
        assert {c.pk for c in qs} == {corps[0].pk, corps[1].pk}

    def test_foreign_or_deleted_id_is_not_found(self, team, corps, foreign):
        with pytest.raises(NotFound, match="Corporation not found"):
            services.select_corporations(team["owner"], ids=[corps[0].pk, foreign[1].pk])
        services.delete_corporation(actor=team["owner"], corporation_id=corps[1].pk)
        with pytest.raises(NotFound):
            services.select_corporations(team["owner"], ids=[corps[1].pk])

    def test_select_all_stays_in_the_company_and_excludes(self, team, corps, foreign):
        qs = services.select_corporations(team["owner"])
        assert {c.pk for c in qs} == {c.pk for c in corps}
        qs = services.select_corporations(team["owner"], exclude_ids=[corps[0].pk])
        assert {c.pk for c in qs} == {corps[1].pk, corps[2].pk}


class TestBulkUpdate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_set_owner(self, team, corps, role):
        actor = team[role]
        qs = services.select_corporations(actor, ids=[c.pk for c in corps])
        changes = {"owner_id": team["member2"].user_id}
        assert services.bulk_update_corporations(actor=actor, corporations=qs, changes=changes) == 3
        owners = Corporation.objects.values_list("owner_id", flat=True)
        assert set(owners) == {team["member2"].user_id}

    def test_owner_clear(self, team, corps):
        qs = services.select_corporations(team["owner"])
        services.bulk_update_corporations(
            actor=team["owner"], corporations=qs, changes={"owner_id": None}
        )
        assert set(Corporation.objects.values_list("owner_id", flat=True)) == {None}

    def test_text_and_address_fields_are_cleaned_and_clearable(self, team, corps):
        qs = services.select_corporations(team["owner"])
        changes = {
            "website": "wagner.example.com",
            "segment": "Tech",
            "zip_code": "01310-100",
            "street": "Av. Paulista",
            "number": "1000",
            "complement": "Sala 1",
            "neighborhood": "Bela Vista",
            "city": "Sao Paulo",
            "state": "sp",
        }
        services.bulk_update_corporations(actor=team["owner"], corporations=qs, changes=changes)
        for corp in Corporation.objects.all():
            assert corp.website == "https://wagner.example.com"
            assert (corp.zip_code, corp.state, corp.segment) == ("01310100", "SP", "Tech")
        qs = services.select_corporations(team["owner"])
        services.bulk_update_corporations(
            actor=team["owner"], corporations=qs, changes={"segment": "", "city": ""}
        )
        assert set(Corporation.objects.values_list("segment", "city")) == {("", "")}

    def test_tag_modes(self, team, corps):
        a, b, c = (tag(team["owner"], n) for n in "abc")

        def run(mode, ids):
            qs = services.select_corporations(team["owner"], ids=[x.pk for x in corps])
            changes = {"tags": {"mode": mode, "ids": [t.pk for t in ids]}}
            services.bulk_update_corporations(actor=team["owner"], corporations=qs, changes=changes)

        services.update_corporation(actor=team["owner"], corporation_id=corps[0].pk, tag_ids=[a.pk])
        run("add", [b])
        assert tag_ids(corps[0]) == {a.pk, b.pk}
        assert tag_ids(corps[1]) == {b.pk}
        run("remove", [a, c])
        assert tag_ids(corps[0]) == {b.pk}
        run("replace", [c])
        assert all(tag_ids(x) == {c.pk} for x in corps)

    def test_invalid_state_rolls_back_after_earlier_ones_changed(self, team, corps, monkeypatch):
        real = services.update_corporation
        calls = []

        def flaky(**kw):
            calls.append(kw["corporation_id"])
            if len(calls) == 3:
                kw["state"] = "ZZ"
            return real(**kw)

        monkeypatch.setattr(services, "update_corporation", flaky)
        qs = services.select_corporations(team["owner"])
        with pytest.raises(InvalidData, match="Invalid state"):
            services.bulk_update_corporations(
                actor=team["owner"], corporations=qs, changes={"city": "Rio", "state": "RJ"}
            )
        assert set(Corporation.objects.values_list("city", "state")) == {("", "")}

    def test_non_member_owner_is_invalid(self, team, corps, foreign):
        qs = services.select_corporations(team["owner"])
        with pytest.raises(InvalidData):
            services.bulk_update_corporations(
                actor=team["owner"], corporations=qs, changes={"owner_id": foreign[0].user_id}
            )

    def test_too_many(self, team, corps, monkeypatch):
        monkeypatch.setattr(services, "MAX_BULK", 2)
        qs = services.select_corporations(team["owner"])
        with pytest.raises(InvalidData, match="max 2"):
            services.bulk_update_corporations(
                actor=team["owner"], corporations=qs, changes={"segment": "X"}
            )
        assert set(Corporation.objects.values_list("segment", flat=True)) == {""}


class TestBulkDelete:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, team, corps, role):
        actor = team[role]
        qs = services.select_corporations(actor, ids=[corps[0].pk, corps[1].pk])
        assert services.bulk_delete_corporations(actor=actor, corporations=qs) == 2
        assert Corporation.objects.count() == 1
        assert Corporation.all_objects.count() == 3

    def test_linked_people_follow_delete_corporation(self, team, corps):
        person = people_services.create_person(
            actor=team["owner"], name="Wagner Vinicius", corporation_id=corps[0].pk
        )
        qs = services.select_corporations(team["owner"], ids=[corps[0].pk])
        services.bulk_delete_corporations(actor=team["owner"], corporations=qs)
        assert not Person.objects.filter(pk=person.pk).exists()

    def test_does_not_touch_other_tenants(self, team, corps, foreign):
        qs = services.select_corporations(team["owner"])
        assert services.bulk_delete_corporations(actor=team["owner"], corporations=qs) == 3
        assert Corporation.objects.get(pk=foreign[1].pk)

    def test_too_many_deletes_nothing(self, team, corps, monkeypatch):
        monkeypatch.setattr(services, "MAX_BULK", 2)
        qs = services.select_corporations(team["owner"])
        with pytest.raises(InvalidData, match="max 2"):
            services.bulk_delete_corporations(actor=team["owner"], corporations=qs)
        assert Corporation.objects.count() == 3
