import pytest

from app.activities import services
from app.companies.models import Company, Role

pytestmark = pytest.mark.django_db

JSON = "application/json"
SHAPE = {"id", "name", "icon", "position", "is_active"}


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/activity-types"


def detail_url(company, activity_type) -> str:
    return f"{list_url(company)}/{activity_type.pk}"


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def call(team):
    return services.create_activity_type(actor=team["owner"], name="Call", icon="phone")


class TestAuthAndTenancy:
    def test_needs_a_token(self, client, company, call):
        assert client.get(list_url(company)).status_code == 401
        assert client.post(list_url(company)).status_code == 401
        assert client.patch(detail_url(company, call)).status_code == 401

    def test_non_member_gets_404(self, stranger, company, call):
        body = {"name": "x", "icon": "phone"}
        assert stranger.get(list_url(company)).status_code == 404
        assert stranger.post(list_url(company), body, content_type=JSON).status_code == 404
        assert stranger.patch(detail_url(company, call), body, content_type=JSON).status_code == 404

    def test_other_tenant(self, as_, company, make_user, make_membership):
        globex = Company.objects.create(name="Globex")
        owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
        theirs = services.create_activity_type(actor=owner, name="Theirs", icon="mail")
        client = as_("owner")
        assert client.get(list_url(company)).json()["count"] == 0
        url = detail_url(company, theirs)
        assert client.patch(url, {"name": "x"}, content_type=JSON).status_code == 404


class TestList:
    @pytest.mark.parametrize("role", ["owner", "admin", "member"])
    def test_every_role_can_read(self, as_, company, call, role):
        body = as_(role).get(list_url(company)).json()
        assert body["count"] == 1
        assert set(body["results"][0]) == SHAPE

    def test_inactive_hidden_unless_requested(self, as_, company, call):
        client = as_("owner")
        client.patch(detail_url(company, call), {"is_active": False}, content_type=JSON)
        assert client.get(list_url(company)).json()["count"] == 0
        assert client.get(list_url(company), {"include_inactive": "true"}).json()["count"] == 1

    def test_pagination(self, as_, team, company):
        for i in range(3):
            services.create_activity_type(actor=team["owner"], name=f"T{i}", icon="flag")
        page = as_("owner").get(list_url(company), {"page_size": 2}).json()
        assert page["count"] == 3
        assert len(page["results"]) == 2
        assert page["next"]


class TestWrite:
    @pytest.mark.parametrize("role", ["owner", "admin"])
    def test_managers_create_and_update(self, as_, company, role):
        client = as_(role)
        response = client.post(
            list_url(company), {"name": " Visit ", "icon": "map-pin"}, content_type=JSON
        )
        assert response.status_code == 201
        out = response.json()
        assert set(out) == SHAPE
        assert out["name"] == "Visit"
        assert out["is_active"] is True
        url = f"{list_url(company)}/{out['id']}"
        response = client.patch(url, {"name": "Trip", "position": 9}, content_type=JSON)
        assert response.status_code == 200
        assert (response.json()["name"], response.json()["position"]) == ("Trip", 9)

    def test_member_is_forbidden(self, as_, company, call):
        client = as_("member")
        body = {"name": "x", "icon": "phone"}
        assert client.post(list_url(company), body, content_type=JSON).status_code == 403
        response = client.patch(detail_url(company, call), body, content_type=JSON)
        assert response.status_code == 403

    @pytest.mark.parametrize(
        "body",
        [
            {"name": "  ", "icon": "phone"},
            {"name": "x" * 51, "icon": "phone"},
            {"name": "x", "icon": "bogus"},
            {"name": "x", "icon": "phone", "position": -1},
            {"icon": "phone"},
        ],
    )
    def test_invalid_create(self, as_, company, body):
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 422

    @pytest.mark.parametrize("field", ["name", "icon", "position", "is_active"])
    def test_patch_rejects_null(self, as_, company, call, field):
        response = as_("owner").patch(detail_url(company, call), {field: None}, content_type=JSON)
        assert response.status_code == 422

    def test_duplicate_name_is_409(self, as_, company, call):
        body = {"name": "call", "icon": "phone"}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 409
