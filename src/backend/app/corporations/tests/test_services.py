import pytest
from django.db.models import Q

from app.common.exceptions import Conflict, InvalidData, NotFound
from app.companies.models import Company, Role
from app.corporations import services
from app.corporations.models import Corporation, CorporationEmail, CorporationPhone
from app.tags import services as tag_services

pytestmark = pytest.mark.django_db

ALL_ROLES = ["owner", "admin", "member"]
CNPJ = "11.222.333/0001-81"
CNPJ_RAW = "11222333000181"
CNPJ2 = "12.abc.345/01de-35"


@pytest.fixture
def outsider(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    return make_membership(make_user("out@example.com"), globex, Role.OWNER)


@pytest.fixture
def corp(team) -> Corporation:
    return services.create_corporation(
        actor=team["owner"],
        name="  Acme   SA ",
        cnpj=CNPJ,
        phones=[{"number": "(11) 99999-8888"}],
        emails=[{"email": "Contact@Acme.com"}],
    )


class TestCreate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_create(self, team, role):
        c = services.create_corporation(actor=team[role], name="acme")
        assert c.name == "acme"  # no title-casing
        assert c.owner == team[role].user
        assert c.company == team[role].company

    def test_full_payload(self, corp):
        assert corp.name == "Acme SA"
        assert corp.cnpj == CNPJ_RAW
        assert [(x.number, x.is_primary) for x in corp.phones.all()] == [("+5511999998888", True)]
        assert [x.email for x in corp.emails.all()] == ["contact@acme.com"]

    def test_normalization(self, team):
        c = services.create_corporation(
            actor=team["owner"],
            name="x",
            cnpj=CNPJ2,
            website=" acme.com ",
            segment=" Retail ",
            zip_code="50.000-123",
            street=" Rua A ",
            number=" 10 ",
            complement=" ap 1 ",
            neighborhood=" Centro ",
            city=" Recife ",
            state=" pe ",
        )
        assert c.cnpj == "12ABC34501DE35"
        assert c.website == "https://acme.com"
        assert (c.segment, c.zip_code, c.street, c.number) == ("Retail", "50000123", "Rua A", "10")
        assert (c.complement, c.neighborhood, c.city, c.state) == ("ap 1", "Centro", "Recife", "PE")

    def test_website_with_scheme_kept(self, team):
        c = services.create_corporation(actor=team["owner"], name="x", website="http://acme.com")
        assert c.website == "http://acme.com"

    def test_blank_name(self, team):
        with pytest.raises(InvalidData):
            services.create_corporation(actor=team["owner"], name="  ")

    @pytest.mark.parametrize(
        ("field", "value", "message"),
        [
            ("cnpj", "11.111.111/1111-11", "Invalid CNPJ"),
            ("cnpj", "123", "Invalid CNPJ"),
            ("website", "not a url", "Invalid website"),
            ("website", "ftp://example.com", "Invalid website"),
            ("zip_code", "1234", "Invalid ZIP code"),
            ("state", "XX", "Invalid state"),
        ],
    )
    def test_invalid_fields(self, team, field, value, message):
        with pytest.raises(InvalidData, match=message):
            services.create_corporation(actor=team["owner"], name="x", **{field: value})

    def test_duplicate_cnpj(self, team, corp):
        with pytest.raises(Conflict, match="CNPJ"):
            services.create_corporation(actor=team["member"], name="x", cnpj=CNPJ_RAW)

    def test_integrity_error_becomes_conflict(self, team, corp, monkeypatch):
        monkeypatch.setattr(services, "_cnpj_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            services.create_corporation(actor=team["owner"], name="x", cnpj=CNPJ)

    def test_cnpj_reusable_in_other_company_and_after_delete(self, team, outsider, corp):
        assert services.create_corporation(actor=outsider, name="x", cnpj=CNPJ).pk
        services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
        assert services.create_corporation(actor=team["owner"], name="y", cnpj=CNPJ).pk

    def test_owner_other_member(self, team):
        c = services.create_corporation(
            actor=team["owner"], name="x", owner_id=team["member"].user_id
        )
        assert c.owner == team["member"].user

    def test_owner_non_member(self, team, outsider):
        with pytest.raises(InvalidData, match="Owner"):
            services.create_corporation(actor=team["owner"], name="x", owner_id=outsider.user_id)

    def test_owner_inactive_user(self, team):
        user = team["member"].user
        user.is_active = False
        user.save()
        with pytest.raises(InvalidData, match="Owner"):
            services.create_corporation(actor=team["owner"], name="x", owner_id=user.pk)

    def test_tags(self, team):
        tag = tag_services.create_tag(actor=team["owner"], name="VIP", entity="corporation")
        c = services.create_corporation(actor=team["owner"], name="x", tag_ids=[tag.pk])
        assert list(c.tags.all()) == [tag]

    def test_foreign_tag_rejected(self, team, outsider):
        tag = tag_services.create_tag(actor=outsider, name="Secret", entity="corporation")
        with pytest.raises(InvalidData, match=f"Unknown tag ids: {tag.pk}"):
            services.create_corporation(actor=team["owner"], name="x", tag_ids=[tag.pk])

    def test_only_corporation_tags_are_accepted(self, team):
        person_tag = tag_services.create_tag(actor=team["owner"], name="P", entity="person")
        with pytest.raises(InvalidData, match=f"Unknown tag ids: {person_tag.pk}"):
            services.create_corporation(actor=team["owner"], name="x", tag_ids=[person_tag.pk])


class TestContacts:
    def test_invalid_phone(self, team):
        with pytest.raises(InvalidData, match="phone"):
            services.create_corporation(
                actor=team["owner"], name="x", phones=[{"number": "+55 11 1234"}]
            )

    def test_invalid_email(self, team):
        with pytest.raises(InvalidData, match="e-mail"):
            services.create_corporation(actor=team["owner"], name="x", emails=[{"email": "nope"}])

    def test_duplicates_in_payload(self, team):
        with pytest.raises(InvalidData, match="Duplicate"):
            services.create_corporation(
                actor=team["owner"],
                name="x",
                phones=[{"number": "(11) 99999-8888"}, {"number": "11999998888"}],
            )

    def test_phone_conflict(self, team, corp):
        with pytest.raises(Conflict, match=r"Phone already belongs to another corporation.*8888"):
            services.create_corporation(
                actor=team["owner"], name="x", phones=[{"number": "11 99999 8888"}]
            )

    def test_email_conflict(self, team, corp):
        with pytest.raises(Conflict, match="E-mail already belongs to another corporation"):
            services.create_corporation(
                actor=team["owner"], name="x", emails=[{"email": "CONTACT@acme.com"}]
            )

    def test_other_company_and_deleted_can_reuse(self, team, outsider, corp):
        data = {"phones": [{"number": "11999998888"}], "emails": [{"email": "contact@acme.com"}]}
        services.create_corporation(actor=outsider, name="x", **data)
        services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
        services.create_corporation(actor=team["owner"], name="y", **data)


class TestReadAndUpdate:
    def test_list_and_get_are_tenant_scoped(self, team, outsider, corp):
        assert list(services.list_corporations(team["member"])) == [corp]
        assert list(services.list_corporations(outsider)) == []
        assert list(services.list_corporations(team["owner"], filters=Q(name="Nobody"))) == []
        assert services.get_corporation(team["member"], corp.pk) == corp
        with pytest.raises(NotFound, match="Corporation not found"):
            services.get_corporation(outsider, corp.pk)

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, team, corp, role):
        c = services.update_corporation(actor=team[role], corporation_id=corp.pk, name="bia")
        assert c.name == "bia"

    def test_other_tenant_not_found(self, outsider, corp):
        with pytest.raises(NotFound):
            services.update_corporation(actor=outsider, corporation_id=corp.pk, name="x")
        with pytest.raises(NotFound):
            services.delete_corporation(actor=outsider, corporation_id=corp.pk)

    def test_unknown_field(self, team, corp):
        with pytest.raises(InvalidData, match="company"):
            services.update_corporation(actor=team["owner"], corporation_id=corp.pk, company="x")

    def test_partial_update_keeps_the_rest(self, team, corp):
        c = services.update_corporation(
            actor=team["owner"], corporation_id=corp.pk, city=" Olinda ", state="pe", website="a.io"
        )
        assert (c.city, c.state, c.website) == ("Olinda", "PE", "https://a.io")
        assert c.cnpj == CNPJ_RAW
        assert c.phones.count() == 1
        assert c.emails.count() == 1

    def test_blank_name(self, team, corp):
        with pytest.raises(InvalidData):
            services.update_corporation(actor=team["owner"], corporation_id=corp.pk, name=" ")

    def test_cnpj_change_clear_and_conflict(self, team, corp):
        other = services.create_corporation(actor=team["owner"], name="o", cnpj=CNPJ2)
        with pytest.raises(Conflict):
            services.update_corporation(actor=team["owner"], corporation_id=other.pk, cnpj=CNPJ)
        same = services.update_corporation(actor=team["owner"], corporation_id=corp.pk, cnpj=CNPJ)
        assert same.cnpj == CNPJ_RAW
        cleared = services.update_corporation(actor=team["owner"], corporation_id=corp.pk, cnpj="")
        assert cleared.cnpj == ""

    def test_owner_set_and_clear(self, team, corp):
        c = services.update_corporation(
            actor=team["owner"], corporation_id=corp.pk, owner_id=team["admin"].user_id
        )
        assert c.owner == team["admin"].user
        c = services.update_corporation(actor=team["owner"], corporation_id=corp.pk, owner_id=None)
        assert c.owner is None
        with pytest.raises(InvalidData):
            services.update_corporation(
                actor=team["owner"], corporation_id=corp.pk, owner_id=999999
            )

    def test_replace_semantics(self, team, corp):
        tag = tag_services.create_tag(actor=team["owner"], name="VIP", entity="corporation")
        tag2 = tag_services.create_tag(actor=team["owner"], name="Hot", entity="corporation")
        services.update_corporation(actor=team["owner"], corporation_id=corp.pk, tag_ids=[tag.pk])
        c = services.update_corporation(
            actor=team["owner"],
            corporation_id=corp.pk,
            tag_ids=[tag2.pk],
            phones=[{"number": "11 3333-4444"}],
            emails=[],
        )
        assert list(c.tags.all()) == [tag2]
        assert [x.number for x in c.phones.all()] == ["+551133334444"]
        assert c.emails.count() == 0

    def test_same_contacts_on_self_allowed(self, team, corp):
        c = services.update_corporation(
            actor=team["owner"], corporation_id=corp.pk, phones=[{"number": "11999998888"}]
        )
        assert c.phones.count() == 1

    def test_contact_conflict_with_other_corporation(self, team, corp):
        other = services.create_corporation(actor=team["owner"], name="o")
        with pytest.raises(Conflict):
            services.update_corporation(
                actor=team["owner"], corporation_id=other.pk, phones=[{"number": "11999998888"}]
            )


class TestDeleteRestore:
    def test_delete_hides(self, team, corp):
        services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
        assert not Corporation.objects.exists()
        assert Corporation.all_objects.get(pk=corp.pk).is_deleted

    def test_restore(self, team, corp):
        services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
        services.restore_corporation(Corporation.all_objects.get(pk=corp.pk))
        assert Corporation.objects.count() == 1

    def test_restore_alive_is_noop(self, corp):
        services.restore_corporation(corp)
        assert Corporation.objects.count() == 1

    @pytest.mark.parametrize(
        "reuse",
        [
            {"cnpj": CNPJ},
            {"phones": [{"number": "11999998888"}]},
            {"emails": [{"email": "contact@acme.com"}]},
        ],
    )
    def test_restore_conflicts(self, team, corp, reuse):
        services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
        services.create_corporation(actor=team["owner"], name="new", **reuse)
        with pytest.raises(Conflict):
            services.restore_corporation(Corporation.all_objects.get(pk=corp.pk))
        assert Corporation.all_objects.get(pk=corp.pk).is_deleted


# ---------- DB guard (concurrent requests skip each other's pre-check) ----------


@pytest.fixture
def no_precheck(monkeypatch):
    monkeypatch.setattr(services, "_check_contacts_free", lambda *a, **k: None)


@pytest.mark.parametrize(
    "contacts",
    [{"phones": [{"number": "11999998888"}]}, {"emails": [{"email": "a@example.com"}]}],
)
def test_db_blocks_duplicate_contact_when_precheck_is_skipped(team, no_precheck, contacts):
    services.create_corporation(actor=team["owner"], name="First", **contacts)
    with pytest.raises(Conflict, match="already belongs to another corporation"):
        services.create_corporation(actor=team["member"], name="Second", **contacts)
    assert Corporation.objects.count() == 1  # the whole create was rolled back


def test_db_blocks_restore_when_precheck_is_skipped(team, no_precheck):
    phones = [{"number": "11999998888"}]
    first = services.create_corporation(actor=team["owner"], name="First", phones=phones)
    services.delete_corporation(actor=team["owner"], corporation_id=first.pk)
    services.create_corporation(actor=team["owner"], name="Second", phones=phones)
    with pytest.raises(Conflict, match="already belongs to another corporation"):
        services.restore_corporation(Corporation.all_objects.get(pk=first.pk))
    assert Corporation.all_objects.get(pk=first.pk).is_deleted


def test_soft_delete_and_restore_toggle_contacts(team):
    corp = services.create_corporation(
        actor=team["owner"],
        name="P",
        phones=[{"number": "11999998888"}],
        emails=[{"email": "p@example.com"}],
    )
    services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
    assert not CorporationPhone.objects.filter(is_alive=True).exists()
    assert not CorporationEmail.objects.filter(is_alive=True).exists()
    services.restore_corporation(Corporation.all_objects.get(pk=corp.pk))
    assert CorporationPhone.objects.get().is_alive
    assert CorporationEmail.objects.get().is_alive
    assert CorporationPhone.objects.get().company_id == corp.company_id
