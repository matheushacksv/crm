import pytest
from django.db.models import Q

from app.common.exceptions import Conflict, InvalidData, NotFound
from app.companies.models import Company, Role
from app.people import services
from app.people.models import Person, PersonEmail, PersonPhone
from app.tags import services as tag_services

pytestmark = pytest.mark.django_db

ALL_ROLES = ["owner", "admin", "member"]
CPF = "529.982.247-25"
CPF2 = "123.456.789-09"


@pytest.fixture
def outsider(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    return make_membership(make_user("out@example.com"), globex, Role.OWNER)


@pytest.fixture
def person(team) -> Person:
    return services.create_person(
        actor=team["owner"],
        name="ana souza",
        cpf=CPF,
        phones=[{"number": "(11) 99999-8888"}],
        emails=[{"email": "Ana@Example.com"}],
    )


class TestCreate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_create(self, team, role):
        p = services.create_person(actor=team[role], name=" joao ")
        assert p.name == "Joao"
        assert p.owner == team[role].user
        assert p.company == team[role].company

    def test_full_payload(self, person):
        assert person.cpf == "52998224725"
        assert [(x.number, x.is_primary, x.type) for x in person.phones.all()] == [
            ("+5511999998888", True, "mobile")
        ]
        assert [(x.email, x.type) for x in person.emails.all()] == [("ana@example.com", "work")]

    def test_blank_name(self, team):
        with pytest.raises(InvalidData):
            services.create_person(actor=team["owner"], name="  ")

    @pytest.mark.parametrize("cpf", ["111.111.111-11", "123"])
    def test_invalid_cpf(self, team, cpf):
        with pytest.raises(InvalidData, match="Invalid CPF"):
            services.create_person(actor=team["owner"], name="x", cpf=cpf)

    def test_duplicate_cpf(self, team, person):
        with pytest.raises(Conflict, match="CPF"):
            services.create_person(actor=team["member"], name="x", cpf="52998224725")

    def test_integrity_error_becomes_conflict(self, team, person, monkeypatch):
        monkeypatch.setattr(services, "_cpf_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            services.create_person(actor=team["owner"], name="x", cpf=CPF)

    def test_cpf_reusable_in_other_company_and_after_delete(self, team, outsider, person):
        assert services.create_person(actor=outsider, name="x", cpf=CPF).pk
        services.delete_person(actor=team["owner"], person_id=person.pk)
        assert services.create_person(actor=team["owner"], name="y", cpf=CPF).pk

    def test_owner_other_member(self, team):
        p = services.create_person(actor=team["owner"], name="x", owner_id=team["member"].user_id)
        assert p.owner == team["member"].user

    def test_owner_non_member(self, team, outsider):
        with pytest.raises(InvalidData, match="Owner"):
            services.create_person(actor=team["owner"], name="x", owner_id=outsider.user_id)

    def test_owner_inactive_user(self, team):
        user = team["member"].user
        user.is_active = False
        user.save()
        with pytest.raises(InvalidData, match="Owner"):
            services.create_person(actor=team["owner"], name="x", owner_id=user.pk)

    def test_tags(self, team):
        tag = tag_services.create_tag(actor=team["owner"], name="VIP")
        p = services.create_person(actor=team["owner"], name="x", tag_ids=[tag.pk])
        assert list(p.tags.all()) == [tag]

    def test_foreign_tag_rejected(self, team, outsider):
        tag = tag_services.create_tag(actor=outsider, name="Secret")
        with pytest.raises(InvalidData, match=f"Unknown tag ids: {tag.pk}"):
            services.create_person(actor=team["owner"], name="x", tag_ids=[tag.pk])


class TestContacts:
    def test_invalid_phone(self, team):
        with pytest.raises(InvalidData, match="phone"):
            services.create_person(
                actor=team["owner"], name="x", phones=[{"number": "+55 11 1234"}]
            )

    def test_foreign_phone_kept(self, team):
        p = services.create_person(
            actor=team["owner"], name="x", phones=[{"number": "+1 (415) 555-0100"}]
        )
        assert p.phones.get().number == "+1 (415) 555-0100"

    def test_invalid_email(self, team):
        with pytest.raises(InvalidData, match="e-mail"):
            services.create_person(actor=team["owner"], name="x", emails=[{"email": "nope"}])

    def test_duplicates_in_payload(self, team):
        with pytest.raises(InvalidData, match="Duplicate"):
            services.create_person(
                actor=team["owner"],
                name="x",
                phones=[{"number": "(11) 99999-8888"}, {"number": "11999998888"}],
            )

    def test_invalid_type(self, team):
        with pytest.raises(InvalidData, match="type"):
            services.create_person(
                actor=team["owner"], name="x", emails=[{"email": "a@b.com", "type": "boss"}]
            )

    def test_two_primaries(self, team):
        with pytest.raises(InvalidData, match="primary"):
            services.create_person(
                actor=team["owner"],
                name="x",
                emails=[
                    {"email": "a@b.com", "is_primary": True},
                    {"email": "c@b.com", "is_primary": True},
                ],
            )

    def test_explicit_primary_kept(self, team):
        p = services.create_person(
            actor=team["owner"],
            name="x",
            emails=[
                {"email": "a@b.com"},
                {"email": "c@b.com", "is_primary": True, "type": "other"},
            ],
        )
        assert [(e.email, e.is_primary) for e in p.emails.all()] == [
            ("c@b.com", True),
            ("a@b.com", False),
        ]

    def test_phone_conflict(self, team, person):
        with pytest.raises(Conflict, match=r"Phone already belongs.*\+5511999998888"):
            services.create_person(
                actor=team["owner"], name="x", phones=[{"number": "11 99999 8888"}]
            )

    def test_email_conflict(self, team, person):
        with pytest.raises(Conflict, match="E-mail already belongs"):
            services.create_person(
                actor=team["owner"], name="x", emails=[{"email": "ANA@example.com"}]
            )

    def test_other_company_and_deleted_can_reuse(self, team, outsider, person):
        data = {"phones": [{"number": "11999998888"}], "emails": [{"email": "ana@example.com"}]}
        services.create_person(actor=outsider, name="x", **data)
        services.delete_person(actor=team["owner"], person_id=person.pk)
        services.create_person(actor=team["owner"], name="y", **data)


class TestReadAndUpdate:
    def test_list_and_get_are_tenant_scoped(self, team, outsider, person):
        assert list(services.list_people(team["member"])) == [person]
        assert list(services.list_people(outsider)) == []
        assert list(services.list_people(team["owner"], filters=Q(name="Nobody"))) == []
        assert services.get_person(team["member"], person.pk) == person
        with pytest.raises(NotFound, match="Person not found"):
            services.get_person(outsider, person.pk)

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, team, person, role):
        p = services.update_person(actor=team[role], person_id=person.pk, name="bia")
        assert p.name == "Bia"

    def test_other_tenant_not_found(self, outsider, person):
        with pytest.raises(NotFound):
            services.update_person(actor=outsider, person_id=person.pk, name="x")
        with pytest.raises(NotFound):
            services.delete_person(actor=outsider, person_id=person.pk)

    def test_unknown_field(self, team, person):
        with pytest.raises(InvalidData, match="first_name"):
            services.update_person(actor=team["owner"], person_id=person.pk, first_name="x")

    def test_partial_update_keeps_the_rest(self, team, person):
        p = services.update_person(actor=team["owner"], person_id=person.pk, name="Ana Lima")
        assert p.cpf == "52998224725"
        assert p.phones.count() == 1
        assert p.emails.count() == 1

    def test_blank_name(self, team, person):
        with pytest.raises(InvalidData):
            services.update_person(actor=team["owner"], person_id=person.pk, name=" ")

    def test_cpf_change_clear_and_conflict(self, team, person):
        other = services.create_person(actor=team["owner"], name="o", cpf=CPF2)
        with pytest.raises(Conflict):
            services.update_person(actor=team["owner"], person_id=other.pk, cpf=CPF)
        same = services.update_person(actor=team["owner"], person_id=person.pk, cpf=CPF)
        assert same.cpf == "52998224725"
        cleared = services.update_person(actor=team["owner"], person_id=person.pk, cpf="")
        assert cleared.cpf == ""

    def test_owner_set_and_clear(self, team, person):
        p = services.update_person(
            actor=team["owner"], person_id=person.pk, owner_id=team["admin"].user_id
        )
        assert p.owner == team["admin"].user
        p = services.update_person(actor=team["owner"], person_id=person.pk, owner_id=None)
        assert p.owner is None
        with pytest.raises(InvalidData):
            services.update_person(actor=team["owner"], person_id=person.pk, owner_id=999999)

    def test_replace_semantics(self, team, person):
        tag = tag_services.create_tag(actor=team["owner"], name="VIP")
        tag2 = tag_services.create_tag(actor=team["owner"], name="Hot")
        services.update_person(actor=team["owner"], person_id=person.pk, tag_ids=[tag.pk])
        p = services.update_person(
            actor=team["owner"],
            person_id=person.pk,
            tag_ids=[tag2.pk],
            phones=[{"number": "11 3333-4444"}],
            emails=[],
        )
        assert list(p.tags.all()) == [tag2]
        assert [x.number for x in p.phones.all()] == ["+551133334444"]
        assert p.emails.count() == 0

    def test_same_contacts_on_self_allowed(self, team, person):
        p = services.update_person(
            actor=team["owner"], person_id=person.pk, phones=[{"number": "11999998888"}]
        )
        assert p.phones.count() == 1

    def test_contact_conflict_with_other_person(self, team, person):
        other = services.create_person(actor=team["owner"], name="o")
        with pytest.raises(Conflict):
            services.update_person(
                actor=team["owner"], person_id=other.pk, phones=[{"number": "11999998888"}]
            )

    def test_names_are_rederived(self, team, person):
        p = services.update_person(actor=team["owner"], person_id=person.pk, name="x DE y")
        assert (p.first_name, p.last_name) == ("X", "de Y")


class TestDeleteRestore:
    def test_delete_hides(self, team, person):
        services.delete_person(actor=team["owner"], person_id=person.pk)
        assert not Person.objects.exists()
        assert Person.all_objects.get(pk=person.pk).is_deleted

    def test_restore(self, team, person):
        services.delete_person(actor=team["owner"], person_id=person.pk)
        services.restore_person(Person.all_objects.get(pk=person.pk))
        assert Person.objects.count() == 1

    def test_restore_alive_is_noop(self, person):
        services.restore_person(person)
        assert Person.objects.count() == 1

    @pytest.mark.parametrize(
        "reuse",
        [
            {"cpf": CPF},
            {"phones": [{"number": "11999998888"}]},
            {"emails": [{"email": "ana@example.com"}]},
        ],
    )
    def test_restore_conflicts(self, team, person, reuse):
        services.delete_person(actor=team["owner"], person_id=person.pk)
        services.create_person(actor=team["owner"], name="new", **reuse)
        with pytest.raises(Conflict):
            services.restore_person(Person.all_objects.get(pk=person.pk))
        assert Person.all_objects.get(pk=person.pk).is_deleted


# ---------- DB guard (concurrent requests skip each other's pre-check) ----------


@pytest.fixture
def no_precheck(monkeypatch):
    monkeypatch.setattr(services, "_check_contacts_free", lambda *a, **k: None)


@pytest.mark.parametrize(
    "contacts",
    [{"phones": [{"number": "11999998888"}]}, {"emails": [{"email": "a@example.com"}]}],
)
def test_db_blocks_duplicate_contact_when_precheck_is_skipped(team, no_precheck, contacts):
    services.create_person(actor=team["owner"], name="First", **contacts)
    with pytest.raises(Conflict, match="already belongs"):
        services.create_person(actor=team["member"], name="Second", **contacts)
    assert Person.objects.count() == 1  # the whole create was rolled back


def test_db_blocks_restore_when_precheck_is_skipped(team, no_precheck):
    phones = [{"number": "11999998888"}]
    first = services.create_person(actor=team["owner"], name="First", phones=phones)
    services.delete_person(actor=team["owner"], person_id=first.pk)
    services.create_person(actor=team["owner"], name="Second", phones=phones)
    with pytest.raises(Conflict, match="already belongs"):
        services.restore_person(Person.all_objects.get(pk=first.pk))
    assert Person.all_objects.get(pk=first.pk).is_deleted


def test_soft_delete_and_restore_toggle_contacts(team):
    person = services.create_person(
        actor=team["owner"],
        name="P",
        phones=[{"number": "11999998888"}],
        emails=[{"email": "p@example.com"}],
    )
    services.delete_person(actor=team["owner"], person_id=person.pk)
    assert not PersonPhone.objects.filter(is_alive=True).exists()
    assert not PersonEmail.objects.filter(is_alive=True).exists()
    services.restore_person(Person.all_objects.get(pk=person.pk))
    assert PersonPhone.objects.get().is_alive
    assert PersonEmail.objects.get().is_alive
    assert PersonPhone.objects.get().company_id == person.company_id


def test_only_person_tags_are_accepted(team):
    corp_tag = tag_services.create_tag(actor=team["owner"], name="Big", entity="corporation")
    with pytest.raises(InvalidData, match=f"Unknown tag ids: {corp_tag.pk}"):
        services.create_person(actor=team["owner"], name="P", tag_ids=[corp_tag.pk])
