import pytest

from app.companies.models import Company, Role
from app.corporations import services as corporation_services
from app.people import services
from app.people.models import Person
from app.tags import services as tag_services

pytestmark = pytest.mark.django_db

JSON = "application/json"
ALL_ROLES = ["owner", "admin", "member"]
CPF = "529.982.247-25"
COUNTS = [
    "open_deals_count",
    "won_deals_count",
    "lost_deals_count",
    "closed_deals_count",
    "activities_count",
    "done_activities_count",
    "pending_activities_count",
    "email_messages_count",
]
SHAPE = {
    "id",
    "name",
    "first_name",
    "last_name",
    "cpf",
    "owner_id",
    "owner_name",
    "corporation_id",
    "corporation_name",
    "tags",
    "phones",
    "emails",
    "custom_fields",
    "created_at",
    "updated_at",
    "next_activity_at",
    "last_activity_at",
    "last_email_received_at",
    "last_email_sent_at",
    "last_activity_updated_at",
    "last_activity_deleted_at",
    "last_activity_updated_by_id",
    "last_activity_deleted_by_id",
    *COUNTS,
}


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/people"


def detail_url(company, person) -> str:
    return f"{list_url(company)}/{person.pk}"


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def person(team):
    return services.create_person(actor=team["owner"], name="maria DA silva", cpf=CPF)


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def other_person(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    return services.create_person(actor=owner, name="Secret")


def names(client, company, query=None):
    return [p["name"] for p in client.get(list_url(company), query or {}).json()["results"]]


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_list_and_create_need_a_token(self, client, company, method):
        assert getattr(client, method)(list_url(company)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, person, method):
        assert getattr(client, method)(detail_url(company, person)).status_code == 401


class TestTenancy:
    def test_non_member_gets_404(self, stranger, company, person):
        assert stranger.get(list_url(company)).status_code == 404
        assert stranger.post(list_url(company), {"name": "x"}, content_type=JSON).status_code == 404
        assert stranger.get(detail_url(company, person)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, other_person):
        assert as_("owner").get(list_url(company)).json()["count"] == 0

    def test_foreign_person_through_own_company_is_404(self, as_, company, other_person):
        client = as_("owner")
        url = detail_url(company, other_person)
        assert client.get(url).status_code == 404
        assert client.patch(url, {"name": "x"}, content_type=JSON).status_code == 404
        assert client.delete(url).status_code == 404
        assert Person.objects.filter(pk=other_person.pk).exists()


class TestShape:
    def test_response_shape(self, as_, team, company):
        tag = tag_services.create_tag(actor=team["owner"], name="VIP", color="#ff0000")
        payload = {
            "name": "maria DA silva",
            "cpf": CPF,
            "tag_ids": [tag.pk],
            "phones": [{"number": "(11) 99999-8888"}],
            "emails": [{"email": "Maria@Example.com"}],
        }
        response = as_("owner").post(list_url(company), payload, content_type=JSON)
        assert response.status_code == 201
        body = response.json()
        assert set(body) == SHAPE
        assert (body["first_name"], body["last_name"]) == ("Maria", "da Silva")
        assert body["cpf"] == "52998224725"
        assert body["owner_id"] == team["owner"].user_id
        assert body["owner_name"] == team["owner"].user.email
        assert body["corporation_name"] is None
        assert body["tags"] == [{"id": tag.pk, "name": "VIP", "color": "#FF0000"}]
        assert body["phones"] == [
            {"number": "+5511999998888", "type": "mobile", "is_primary": True}
        ]
        assert body["emails"] == [
            {"email": "maria@example.com", "type": "work", "is_primary": True}
        ]
        assert all(body[f] == 0 for f in COUNTS)
        assert body["next_activity_at"] is None
        assert body["last_activity_deleted_by_id"] is None


class TestList:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_read(self, as_, company, person, role):
        body = as_(role).get(list_url(company)).json()
        assert body["count"] == 1
        assert set(body["results"][0]) == SHAPE

    def test_search(self, as_, team, company, person):
        services.create_person(
            actor=team["owner"],
            name="Joao",
            phones=[{"number": "(21) 98888-7777"}],
            emails=[{"email": "joao@acme.com"}],
        )
        client = as_("owner")
        assert names(client, company, {"search": "maria"}) == ["Maria da Silva"]
        assert names(client, company, {"search": "52998"}) == ["Maria da Silva"]
        assert names(client, company, {"search": "98888"}) == ["Joao"]
        assert names(client, company, {"search": "acme.com"}) == ["Joao"]

    def test_search_does_not_duplicate_people(self, as_, team, company):
        services.create_person(
            actor=team["owner"],
            name="Ana",
            phones=[{"number": "11999990001"}, {"number": "11999990002"}],
        )
        body = as_("owner").get(list_url(company), {"search": "9999000"}).json()
        assert (body["count"], len(body["results"])) == (1, 1)

    def test_ordering(self, as_, team, company, person):
        services.create_person(actor=team["owner"], name="alpha")
        services.create_person(actor=team["owner"], name="Zeta")
        client = as_("owner")
        assert names(client, company) == ["Alpha", "Maria da Silva", "Zeta"]
        assert names(client, company, {"ordering": "-name"}) == ["Zeta", "Maria da Silva", "Alpha"]
        assert names(client, company, {"ordering": "-created_at"}) == [
            "Zeta",
            "Alpha",
            "Maria da Silva",
        ]

    def test_filters(self, as_, team, company, person):
        tag = tag_services.create_tag(actor=team["owner"], name="VIP")
        services.create_person(
            actor=team["owner"], name="Tagged", tag_ids=[tag.pk], owner_id=team["member"].user_id
        )
        client = as_("owner")
        assert names(client, company, {"tag_id": tag.pk}) == ["Tagged"]
        assert names(client, company, {"owner_id": team["member"].user_id}) == ["Tagged"]
        assert names(client, company, {"created_after": "2999-01-01T00:00:00Z"}) == []
        assert len(names(client, company, {"created_before": "2999-01-01T00:00:00Z"})) == 2

    def test_names_the_owner_and_the_corporation(self, as_, team, company):
        owner = team["member"].user
        owner.name = "Bia Souza"
        owner.save()
        corp = corporation_services.create_corporation(actor=team["owner"], name="Acme Ltda")
        services.create_person(
            actor=team["owner"], name="Ana", owner_id=owner.pk, corporation_id=corp.pk
        )

        [body] = as_("owner").get(list_url(company)).json()["results"]

        assert (body["owner_name"], body["corporation_name"]) == ("Bia Souza", "Acme Ltda")


class TestCreate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_create(self, as_, company, role):
        response = as_(role).post(list_url(company), {"name": " Ana "}, content_type=JSON)
        assert response.status_code == 201
        assert response.json()["name"] == "Ana"

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": "  "},
            {},
            {"name": "x" * 256},
            {"name": "x", "cpf": "123.456.789-00"},
            {"name": "x", "cpf": "1" * 15},
            {"name": "x", "phones": [{"number": "(11) 12345-6789"}]},
            {"name": "x", "phones": [{"number": ""}]},
            {"name": "x", "phones": [{"number": "11999998888", "type": "fax"}]},
            {"name": "x", "emails": [{"email": "not-an-email"}]},
            {"name": "x", "emails": [{"email": "a@b.com", "type": "nope"}]},
            {"name": "x", "owner_id": 999999},
            {"name": "x", "tag_ids": [999999]},
        ],
    )
    def test_invalid_input(self, as_, company, payload):
        assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422

    @pytest.mark.parametrize(
        "payload",
        [
            {"cpf": CPF},
            {"phones": [{"number": "(11) 99999-8888"}]},
            {"emails": [{"email": "A@b.com"}]},
        ],
    )
    def test_duplicates(self, as_, team, company, payload):
        services.create_person(
            actor=team["owner"],
            name="First",
            cpf=CPF,
            phones=[{"number": "11999998888"}],
            emails=[{"email": "a@b.com"}],
        )
        response = as_("member").post(
            list_url(company), {"name": "Second", **payload}, content_type=JSON
        )
        assert response.status_code == 409


class TestDetailUpdateDelete:
    def test_detail(self, as_, company, person):
        response = as_("member").get(detail_url(company, person))
        assert response.status_code == 200
        assert response.json()["id"] == person.pk

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, as_, company, person, role):
        response = as_(role).patch(detail_url(company, person), {"name": "Bia"}, content_type=JSON)
        assert response.status_code == 200
        assert response.json()["name"] == "Bia"
        assert response.json()["cpf"] == "52998224725"

    def test_patch_replaces_phones_and_tags(self, as_, team, company):
        tag1 = tag_services.create_tag(actor=team["owner"], name="A")
        tag2 = tag_services.create_tag(actor=team["owner"], name="B")
        person = services.create_person(
            actor=team["owner"],
            name="Ana",
            tag_ids=[tag1.pk],
            phones=[{"number": "11999990001"}, {"number": "11999990002"}],
            emails=[{"email": "ana@x.com"}],
        )
        client = as_("owner")
        body = client.patch(
            detail_url(company, person),
            {"phones": [{"number": "11999990003"}], "tag_ids": [tag2.pk]},
            content_type=JSON,
        ).json()
        assert [p["number"] for p in body["phones"]] == ["+5511999990003"]
        assert [t["id"] for t in body["tags"]] == [tag2.pk]
        assert [e["email"] for e in body["emails"]] == ["ana@x.com"]
        body = client.patch(
            detail_url(company, person),
            {"phones": [], "emails": [], "tag_ids": []},
            content_type=JSON,
        ).json()
        assert (body["phones"], body["emails"], body["tags"]) == ([], [], [])

    def test_owner_null_clears_owner(self, as_, company, person):
        assert person.owner_id is not None
        response = as_("owner").patch(
            detail_url(company, person), {"owner_id": None}, content_type=JSON
        )
        assert response.status_code == 200
        assert response.json()["owner_id"] is None

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": None},
            {"cpf": None},
            {"tag_ids": None},
            {"phones": None},
            {"emails": None},
            {"name": ""},
        ],
    )
    def test_update_invalid(self, as_, company, person, payload):
        response = as_("owner").patch(detail_url(company, person), payload, content_type=JSON)
        assert response.status_code == 422

    def test_update_invalid_cpf(self, as_, company, person):
        response = as_("owner").patch(
            detail_url(company, person), {"cpf": "123"}, content_type=JSON
        )
        assert response.status_code == 422

    def test_update_duplicate_cpf(self, as_, team, company, person):
        other = services.create_person(actor=team["owner"], name="Other")
        response = as_("owner").patch(detail_url(company, other), {"cpf": CPF}, content_type=JSON)
        assert response.status_code == 409

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, as_, company, person, role):
        client = as_(role)
        assert client.delete(detail_url(company, person)).status_code == 204
        assert client.get(detail_url(company, person)).status_code == 404
        assert client.get(list_url(company)).json()["count"] == 0


def test_deleted_tag_is_hidden_from_person(team, as_, person):
    tag = tag_services.create_tag(actor=team["owner"], name="Old")
    services.update_person(actor=team["owner"], person_id=person.pk, tag_ids=[tag.pk])
    tag_services.delete_tag(actor=team["owner"], tag_id=tag.pk)
    company = team["owner"].company
    assert as_("member").get(detail_url(company, person)).json()["tags"] == []
    assert as_("member").get(list_url(company)).json()["results"][0]["tags"] == []
