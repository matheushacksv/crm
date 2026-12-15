import pytest

from app.companies.models import Company, Role
from app.tags import services
from app.tags.models import Tag

pytestmark = pytest.mark.django_db

JSON = "application/json"
ALL_ROLES = ["owner", "admin", "member"]
SHAPE = {"id", "name", "color", "entity", "created_at", "updated_at"}


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/tags"


def detail_url(company, tag) -> str:
    return f"{list_url(company)}/{tag.pk}"


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def tag(team):
    return services.create_tag(actor=team["owner"], name="VIP", color="#ff0000")


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def other_tag(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    return services.create_tag(actor=owner, name="Secret")


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_list_and_create_need_a_token(self, client, company, method):
        assert getattr(client, method)(list_url(company)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, tag, method):
        assert getattr(client, method)(detail_url(company, tag)).status_code == 401


class TestTenancy:
    def test_non_member_gets_404(self, stranger, company, tag):
        assert stranger.get(list_url(company)).status_code == 404
        assert stranger.post(list_url(company), {"name": "x"}, content_type=JSON).status_code == 404
        assert stranger.get(detail_url(company, tag)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, other_tag):
        assert as_("owner").get(list_url(company)).json()["count"] == 0

    def test_foreign_tag_through_own_company_is_404(self, as_, company, other_tag):
        client = as_("owner")
        url = detail_url(company, other_tag)
        assert client.get(url).status_code == 404
        assert client.patch(url, {"name": "x"}, content_type=JSON).status_code == 404
        assert client.delete(url).status_code == 404
        assert Tag.objects.filter(pk=other_tag.pk).exists()


class TestList:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_read(self, as_, company, tag, role):
        body = as_(role).get(list_url(company)).json()
        assert body["count"] == 1
        item = body["results"][0]
        assert set(item) == SHAPE
        assert (item["name"], item["color"]) == ("VIP", "#FF0000")

    def test_search(self, as_, team, company, tag):
        services.create_tag(actor=team["owner"], name="Cold")
        results = as_("owner").get(list_url(company), {"search": "vi"}).json()["results"]
        assert [t["name"] for t in results] == ["VIP"]

    def test_ordering(self, as_, team, company, tag):
        services.create_tag(actor=team["owner"], name="alpha")
        services.create_tag(actor=team["owner"], name="Zeta")

        def names(query):
            body = as_("owner").get(list_url(company), query).json()
            return [t["name"] for t in body["results"]]

        assert names({}) == ["alpha", "VIP", "Zeta"]
        assert names({"ordering": "-name"}) == ["Zeta", "VIP", "alpha"]
        assert names({"ordering": "-created_at"}) == ["Zeta", "alpha", "VIP"]


class TestCreate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_create(self, as_, company, role):
        payload = {"name": " Hot ", "color": "#abcdef"}
        response = as_(role).post(list_url(company), payload, content_type=JSON)
        assert response.status_code == 201
        body = response.json()
        assert (body["name"], body["color"]) == ("Hot", "#ABCDEF")
        assert set(body) == SHAPE

    def test_default_color(self, as_, company):
        response = as_("member").post(list_url(company), {"name": "Hot"}, content_type=JSON)
        assert response.json()["color"] == "#808080"

    def test_name_max_length(self, as_, company):
        response = as_("owner").post(list_url(company), {"name": "x" * 30}, content_type=JSON)
        assert response.status_code == 201

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": "  "},
            {},
            {"name": "x" * 31},
            {"name": "x", "color": "red"},
            {"name": "x", "color": "#12345"},
        ],
    )
    def test_invalid_input(self, as_, company, payload):
        assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422

    def test_duplicate(self, as_, company, tag):
        response = as_("member").post(list_url(company), {"name": "vip"}, content_type=JSON)
        assert response.status_code == 409
        assert response.json() == {"detail": "A tag with this name already exists."}


class TestDetailUpdateDelete:
    def test_detail(self, as_, company, tag):
        response = as_("member").get(detail_url(company, tag))
        assert response.status_code == 200
        assert response.json()["id"] == tag.pk

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, as_, company, tag, role):
        response = as_(role).patch(
            detail_url(company, tag), {"color": "#00ff00"}, content_type=JSON
        )
        assert response.status_code == 200
        assert (response.json()["name"], response.json()["color"]) == ("VIP", "#00FF00")

    @pytest.mark.parametrize(
        "payload",
        [{"name": None}, {"color": None}, {"name": ""}, {"name": "x" * 31}, {"color": "bad"}],
    )
    def test_update_invalid(self, as_, company, tag, payload):
        response = as_("owner").patch(detail_url(company, tag), payload, content_type=JSON)
        assert response.status_code == 422

    def test_update_duplicate(self, as_, team, company, tag):
        other = services.create_tag(actor=team["owner"], name="Other")
        response = as_("owner").patch(
            detail_url(company, other), {"name": "vip"}, content_type=JSON
        )
        assert response.status_code == 409

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, as_, company, tag, role):
        client = as_(role)
        assert client.delete(detail_url(company, tag)).status_code == 204
        assert client.get(detail_url(company, tag)).status_code == 404
        assert client.get(list_url(company)).json()["count"] == 0


def test_entity_create_filter_and_shape(team, as_):
    company = team["owner"].company
    client = as_("member")
    created = client.post(
        list_url(company), {"name": "Big", "entity": "corporation"}, "application/json"
    )
    assert created.status_code == 201
    assert created.json()["entity"] == "corporation"
    client.post(list_url(company), {"name": "Big"}, "application/json")
    rows = client.get(list_url(company), {"entity": "corporation"}).json()["results"]
    assert [(r["name"], r["entity"]) for r in rows] == [("Big", "corporation")]
    bad = client.post(list_url(company), {"name": "x", "entity": "planet"}, "application/json")
    assert bad.status_code == 422
