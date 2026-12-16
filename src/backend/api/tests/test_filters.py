import pytest

from app.companies.models import Company, Role
from app.filters import services

pytestmark = pytest.mark.django_db

JSON = "application/json"
SHAPE = {
    "id",
    "name",
    "visibility",
    "scope",
    "conditions",
    "owner_id",
    "owner_name",
    "created_at",
    "updated_at",
}
COND = {"entity": "deal", "field": "name", "operator": "contains", "value": "x"}
GOOD = {"all": [COND]}


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/filters"


def detail_url(company, f) -> str:
    return f"{list_url(company)}/{f.pk}"


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def saved(team):
    return services.create_filter(
        actor=team["owner"], name="Hot", visibility="company", conditions=GOOD
    )


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


def test_needs_a_token(client, company, saved):
    for method in ("get", "post"):
        assert getattr(client, method)(list_url(company)).status_code == 401
    for method in ("get", "patch", "delete"):
        assert getattr(client, method)(detail_url(company, saved)).status_code == 401
    assert client.get(f"{list_url(company)}/favorites").status_code == 401
    assert client.put(f"{list_url(company)}/favorites").status_code == 401


def test_non_member_gets_404(stranger, company, saved):
    assert stranger.get(list_url(company)).status_code == 404
    assert (
        stranger.post(
            list_url(company), {"name": "x", "conditions": {}}, content_type=JSON
        ).status_code
        == 404
    )
    assert stranger.get(detail_url(company, saved)).status_code == 404
    assert stranger.get(f"{list_url(company)}/favorites").status_code == 404
    assert (
        stranger.put(f"{list_url(company)}/favorites", {"keys": []}, content_type=JSON).status_code
        == 404
    )


def test_other_tenant_filter_is_404(as_, company, make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    other = services.create_filter(actor=owner, name="S", visibility="company", conditions=GOOD)
    assert as_("owner").get(detail_url(company, other)).status_code == 404
    assert as_("owner").get(list_url(company)).json()["count"] == 0


def test_create(as_, company, team):
    response = as_("member").post(
        list_url(company), {"name": "  Mine  ", "conditions": GOOD}, content_type=JSON
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == SHAPE
    assert body["name"] == "Mine"
    assert body["visibility"] == "private"
    assert body["scope"] == "funnel"
    assert body["owner_id"] == team["member"].user_id
    assert body["conditions"]["all"][0]["field"] == "name"
    assert body["conditions"]["any"] == []


def test_create_list_scope_and_filter_by_scope(as_, company, saved):
    client = as_("owner")
    response = client.post(
        list_url(company), {"name": "L", "scope": "list", "conditions": GOOD}, content_type=JSON
    )
    assert response.status_code == 201
    assert response.json()["scope"] == "list"

    def names(params):
        return [r["name"] for r in client.get(list_url(company), params).json()["results"]]

    assert names({"scope": "list"}) == ["L"]
    assert names({"scope": "funnel"}) == ["Hot"]
    assert names({}) == ["Hot", "L"]
    assert client.get(list_url(company), {"scope": "nope"}).status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"conditions": GOOD},
        {"name": "x", "conditions": GOOD, "scope": "nope"},
        {"name": " ", "conditions": GOOD},
        {"name": "x" * 101, "conditions": GOOD},
        {"name": "x"},
        {"name": "x", "conditions": GOOD, "visibility": "nope"},
        {"name": "x", "conditions": {"all": [{**COND, "field": "nope"}]}},
        {"name": "x", "conditions": {"all": [{**COND, "operator": "nope"}]}},
    ],
)
def test_create_422(as_, company, payload):
    assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422


def test_detail_and_visibility(as_, company, saved, team):
    assert set(as_("member").get(detail_url(company, saved)).json()) == SHAPE
    assert as_("member").get(detail_url(company, saved)).json()["owner_name"] == (
        team["owner"].user.name or team["owner"].user.email
    )
    private = services.create_filter(
        actor=team["admin"], name="P", visibility="private", conditions=GOOD
    )
    assert as_("owner").get(detail_url(company, private)).status_code == 404


def test_patch(as_, company, saved):
    response = as_("owner").patch(
        detail_url(company, saved),
        {"name": "Cold", "visibility": "private", "conditions": {"any": [COND]}},
        content_type=JSON,
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["visibility"]) == ("Cold", "private")
    assert body["conditions"]["any"][0]["field"] == "name"
    only_name = as_("owner").patch(detail_url(company, saved), {"name": "C2"}, content_type=JSON)
    assert only_name.json()["visibility"] == "private"


@pytest.mark.parametrize(
    "payload",
    [
        {"name": None},
        {"visibility": None},
        {"conditions": None},
        {"name": ""},
        {"conditions": {"all": [{**COND, "field": "nope"}]}},
    ],
)
def test_patch_422(as_, company, saved, payload):
    response = as_("owner").patch(detail_url(company, saved), payload, content_type=JSON)
    assert response.status_code == 422


def test_patch_ignores_scope(as_, company, saved):
    response = as_("owner").patch(detail_url(company, saved), {"scope": "list"}, content_type=JSON)
    assert response.status_code == 200
    assert response.json()["scope"] == "funnel"


def test_member_cannot_change_others_filter(as_, company, saved):
    member = as_("member")
    assert (
        member.patch(detail_url(company, saved), {"name": "z"}, content_type=JSON).status_code
        == 403
    )
    assert member.delete(detail_url(company, saved)).status_code == 403


def test_delete(as_, company, saved):
    assert as_("admin").delete(detail_url(company, saved)).status_code == 204
    assert as_("admin").get(detail_url(company, saved)).status_code == 404


def test_list_search_and_ordering(as_, company, team, saved):
    services.create_filter(actor=team["member"], name="alpha", visibility="private", conditions={})
    services.create_filter(actor=team["admin"], name="Zed", visibility="private", conditions={})
    client = as_("member")

    def names(params):
        results = client.get(list_url(company), params).json()["results"]
        return [r["name"] for r in results]

    assert names({}) == ["alpha", "Hot"]
    assert names({"ordering": "-name"}) == ["Hot", "alpha"]
    assert names({"search": "ALP"}) == ["alpha"]
    assert client.get(list_url(company)).json()["count"] == 2


def test_favorites(as_, company):
    client = as_("member")
    url = f"{list_url(company)}/favorites"
    assert client.get(url).json() == {"keys": []}
    response = client.put(url, {"keys": ["won", "saved:3", "won"]}, content_type=JSON)
    assert response.status_code == 200
    assert response.json() == {"keys": ["won", "saved:3"]}
    assert client.get(url).json() == {"keys": ["won", "saved:3"]}
    assert as_("owner").get(url).json() == {"keys": []}


@pytest.mark.parametrize("keys", [["Bad Key"], ["a" * 61], [""], ["ok", "UPPER"]])
def test_favorites_bad_key_422(as_, company, keys):
    url = f"{list_url(company)}/favorites"
    assert as_("owner").put(url, {"keys": keys}, content_type=JSON).status_code == 422


def test_favorites_over_limit_422(as_, company):
    url = f"{list_url(company)}/favorites"
    keys = [f"k{i}" for i in range(101)]
    assert as_("owner").put(url, {"keys": keys}, content_type=JSON).status_code == 422
