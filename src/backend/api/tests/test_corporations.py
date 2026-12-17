import pytest

from app.companies.models import Company, Role
from app.corporations import services
from app.corporations.models import Corporation
from app.tags import services as tag_services
from app.tags.models import TagEntity

pytestmark = pytest.mark.django_db

JSON = "application/json"
ALL_ROLES = ["owner", "admin", "member"]
CNPJ = "11.222.333/0001-81"
ALNUM_CNPJ = "12.ABC.345/01DE-35"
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
    "cnpj",
    "website",
    "segment",
    "zip_code",
    "street",
    "number",
    "complement",
    "neighborhood",
    "city",
    "state",
    "owner_id",
    "owner_name",
    "people_count",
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
    return f"/api/companies/{company.pk}/corporations"


def detail_url(company, corporation) -> str:
    return f"{list_url(company)}/{corporation.pk}"


def corp_tag(actor, name="VIP", **kwargs):
    return tag_services.create_tag(actor=actor, name=name, entity=TagEntity.CORPORATION, **kwargs)


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def corporation(team):
    return services.create_corporation(actor=team["owner"], name="acme LTDA", cnpj=CNPJ)


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def other_corporation(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    return services.create_corporation(actor=owner, name="Secret")


def names(client, company, query=None):
    return [c["name"] for c in client.get(list_url(company), query or {}).json()["results"]]


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_list_and_create_need_a_token(self, client, company, method):
        assert getattr(client, method)(list_url(company)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, corporation, method):
        assert getattr(client, method)(detail_url(company, corporation)).status_code == 401


class TestTenancy:
    def test_non_member_gets_404(self, stranger, company, corporation):
        assert stranger.get(list_url(company)).status_code == 404
        assert stranger.post(list_url(company), {"name": "x"}, content_type=JSON).status_code == 404
        assert stranger.get(detail_url(company, corporation)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, other_corporation):
        assert as_("owner").get(list_url(company)).json()["count"] == 0

    def test_foreign_corporation_through_own_company_is_404(self, as_, company, other_corporation):
        client = as_("owner")
        url = detail_url(company, other_corporation)
        assert client.get(url).status_code == 404
        assert client.patch(url, {"name": "x"}, content_type=JSON).status_code == 404
        assert client.delete(url).status_code == 404
        assert Corporation.objects.filter(pk=other_corporation.pk).exists()


class TestShape:
    def test_response_shape(self, as_, team, company):
        tag = corp_tag(team["owner"], color="#ff0000")
        payload = {
            "name": "acme LTDA",
            "cnpj": ALNUM_CNPJ,
            "website": "acme.com",
            "segment": "Tech",
            "zip_code": "01310-100",
            "street": "Av. Paulista",
            "number": "1000",
            "complement": "Sala 1",
            "neighborhood": "Bela Vista",
            "city": "Sao Paulo",
            "state": "sp",
            "tag_ids": [tag.pk],
            "phones": [{"number": "(11) 99999-8888"}],
            "emails": [{"email": "Contact@Acme.com"}],
        }
        response = as_("owner").post(list_url(company), payload, content_type=JSON)
        assert response.status_code == 201
        body = response.json()
        assert set(body) == SHAPE
        assert body["cnpj"] == "12ABC34501DE35"
        assert body["website"] == "https://acme.com"
        assert (body["zip_code"], body["state"]) == ("01310100", "SP")
        assert body["owner_id"] == team["owner"].user_id
        assert body["owner_name"] == team["owner"].user.email
        assert body["tags"] == [{"id": tag.pk, "name": "VIP", "color": "#FF0000"}]
        assert body["phones"] == [
            {"number": "+5511999998888", "type": "mobile", "is_primary": True}
        ]
        assert body["emails"] == [{"email": "contact@acme.com", "type": "work", "is_primary": True}]
        assert all(body[f] == 0 for f in COUNTS)
        assert body["next_activity_at"] is None
        assert body["last_activity_deleted_by_id"] is None


class TestList:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_read(self, as_, company, corporation, role):
        body = as_(role).get(list_url(company)).json()
        assert body["count"] == 1
        assert set(body["results"][0]) == SHAPE

    def test_search(self, as_, team, company, corporation):
        services.create_corporation(
            actor=team["owner"],
            name="Initech",
            city="Curitiba",
            phones=[{"number": "(21) 98888-7777"}],
            emails=[{"email": "hi@initech.com"}],
        )
        client = as_("owner")
        assert names(client, company, {"search": "acme"}) == ["acme LTDA"]
        assert names(client, company, {"search": "11222333"}) == ["acme LTDA"]
        assert names(client, company, {"search": "98888"}) == ["Initech"]
        assert names(client, company, {"search": "initech.com"}) == ["Initech"]
        assert names(client, company, {"search": "curitiba"}) == ["Initech"]

    def test_search_does_not_duplicate_corporations(self, as_, team, company):
        services.create_corporation(
            actor=team["owner"],
            name="Dup",
            phones=[{"number": "11999990001"}, {"number": "11999990002"}],
        )
        body = as_("owner").get(list_url(company), {"search": "9999000"}).json()
        assert (body["count"], len(body["results"])) == (1, 1)

    def test_ordering(self, as_, team, company, corporation):
        services.create_corporation(actor=team["owner"], name="alpha", city="zeta city")
        services.create_corporation(actor=team["owner"], name="Zeta", city="Alpha city")
        client = as_("owner")
        assert names(client, company) == ["acme LTDA", "alpha", "Zeta"]
        assert names(client, company, {"ordering": "-name"}) == ["Zeta", "alpha", "acme LTDA"]
        assert names(client, company, {"ordering": "-created_at"}) == [
            "Zeta",
            "alpha",
            "acme LTDA",
        ]
        # empty city sorts first for Lower() asc; then "alpha city" < "zeta city"
        assert names(client, company, {"ordering": "city"}) == ["acme LTDA", "Zeta", "alpha"]

    def test_filters(self, as_, team, company, corporation):
        tag = corp_tag(team["owner"])
        services.create_corporation(
            actor=team["owner"],
            name="Tagged",
            tag_ids=[tag.pk],
            owner_id=team["member"].user_id,
            state="RJ",
            city="Niteroi",
        )
        client = as_("owner")
        assert names(client, company, {"tag_id": tag.pk}) == ["Tagged"]
        assert names(client, company, {"owner_id": team["member"].user_id}) == ["Tagged"]
        assert names(client, company, {"state": "RJ"}) == ["Tagged"]
        assert names(client, company, {"city": "niteroi"}) == ["Tagged"]
        assert names(client, company, {"created_after": "2999-01-01T00:00:00Z"}) == []
        assert len(names(client, company, {"created_before": "2999-01-01T00:00:00Z"})) == 2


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
            {"name": "x", "cnpj": "11.222.333/0001-82"},
            {"name": "x", "cnpj": "1" * 19},
            {"name": "x", "website": "not a url"},
            {"name": "x", "website": "a" * 201},
            {"name": "x", "zip_code": "123"},
            {"name": "x", "zip_code": "1" * 10},
            {"name": "x", "state": "XX"},
            {"name": "x", "state": "SPP"},
            {"name": "x", "phones": [{"number": "(11) 12345-6789"}]},
            {"name": "x", "phones": [{"number": ""}]},
            {"name": "x", "emails": [{"email": "not-an-email"}]},
            {"name": "x", "owner_id": 999999},
            {"name": "x", "tag_ids": [999999]},
        ],
    )
    def test_invalid_input(self, as_, company, payload):
        assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422

    def test_person_tag_is_rejected(self, as_, team, company):
        person_tag = tag_services.create_tag(actor=team["owner"], name="P")
        response = as_("owner").post(
            list_url(company), {"name": "x", "tag_ids": [person_tag.pk]}, content_type=JSON
        )
        assert response.status_code == 422

    @pytest.mark.parametrize(
        "payload",
        [
            {"cnpj": CNPJ},
            {"phones": [{"number": "(11) 99999-8888"}]},
            {"emails": [{"email": "A@b.com"}]},
        ],
    )
    def test_duplicates(self, as_, team, company, payload):
        services.create_corporation(
            actor=team["owner"],
            name="First",
            cnpj=CNPJ,
            phones=[{"number": "11999998888"}],
            emails=[{"email": "a@b.com"}],
        )
        response = as_("member").post(
            list_url(company), {"name": "Second", **payload}, content_type=JSON
        )
        assert response.status_code == 409


class TestDetailUpdateDelete:
    def test_detail(self, as_, company, corporation):
        response = as_("member").get(detail_url(company, corporation))
        assert response.status_code == 200
        assert response.json()["id"] == corporation.pk

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, as_, company, corporation, role):
        response = as_(role).patch(
            detail_url(company, corporation), {"name": "Bia", "city": "Rio"}, content_type=JSON
        )
        assert response.status_code == 200
        assert (response.json()["name"], response.json()["city"]) == ("Bia", "Rio")
        assert response.json()["cnpj"] == "11222333000181"

    def test_patch_replaces_phones_and_tags(self, as_, team, company):
        tag1 = corp_tag(team["owner"], "A")
        tag2 = corp_tag(team["owner"], "B")
        corporation = services.create_corporation(
            actor=team["owner"],
            name="Ana",
            tag_ids=[tag1.pk],
            phones=[{"number": "11999990001"}, {"number": "11999990002"}],
            emails=[{"email": "ana@x.com"}],
        )
        client = as_("owner")
        body = client.patch(
            detail_url(company, corporation),
            {"phones": [{"number": "11999990003"}], "tag_ids": [tag2.pk]},
            content_type=JSON,
        ).json()
        assert [p["number"] for p in body["phones"]] == ["+5511999990003"]
        assert [t["id"] for t in body["tags"]] == [tag2.pk]
        assert [e["email"] for e in body["emails"]] == ["ana@x.com"]
        body = client.patch(
            detail_url(company, corporation),
            {"phones": [], "emails": [], "tag_ids": []},
            content_type=JSON,
        ).json()
        assert (body["phones"], body["emails"], body["tags"]) == ([], [], [])

    def test_owner_null_clears_owner(self, as_, company, corporation):
        assert corporation.owner_id is not None
        response = as_("owner").patch(
            detail_url(company, corporation), {"owner_id": None}, content_type=JSON
        )
        assert response.status_code == 200
        assert response.json()["owner_id"] is None
        assert response.json()["owner_name"] is None

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": None},
            {"cnpj": None},
            {"website": None},
            {"state": None},
            {"tag_ids": None},
            {"phones": None},
            {"emails": None},
            {"name": ""},
            {"cnpj": "123"},
            {"state": "XX"},
        ],
    )
    def test_update_invalid(self, as_, company, corporation, payload):
        response = as_("owner").patch(detail_url(company, corporation), payload, content_type=JSON)
        assert response.status_code == 422

    def test_update_duplicate_cnpj(self, as_, team, company, corporation):
        other = services.create_corporation(actor=team["owner"], name="Other")
        response = as_("owner").patch(detail_url(company, other), {"cnpj": CNPJ}, content_type=JSON)
        assert response.status_code == 409

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, as_, company, corporation, role):
        client = as_(role)
        assert client.delete(detail_url(company, corporation)).status_code == 204
        assert client.get(detail_url(company, corporation)).status_code == 404
        assert client.get(list_url(company)).json()["count"] == 0


def test_deleted_tag_is_hidden_from_corporation(team, as_, corporation):
    tag = corp_tag(team["owner"], "Old")
    services.update_corporation(
        actor=team["owner"], corporation_id=corporation.pk, tag_ids=[tag.pk]
    )
    tag_services.delete_tag(actor=team["owner"], tag_id=tag.pk)
    company = team["owner"].company
    assert as_("member").get(detail_url(company, corporation)).json()["tags"] == []
    assert as_("member").get(list_url(company)).json()["results"][0]["tags"] == []
