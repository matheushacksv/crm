import pytest

from app.companies.models import Company, Role
from app.corporations import services
from app.corporations.models import Corporation

pytestmark = pytest.mark.django_db

JSON = "application/json"


def url(company, action) -> str:
    return f"/api/companies/{company.pk}/corporations/bulk-{action}"


@pytest.fixture
def owner_client(team, make_api_client):
    return make_api_client(team["owner"].user)


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def corps(team):
    return [
        services.create_corporation(actor=team["owner"], name=name)
        for name in ("Wagner Vinicius alpha", "Wagner Vinicius beta", "Wagner Vinicius gamma")
    ]


def post(client, company, action, body):
    return client.post(url(company, action), body, content_type=JSON)


class TestAuth:
    @pytest.mark.parametrize("action", ["update", "delete"])
    def test_needs_a_token(self, client, company, action):
        assert client.post(url(company, action)).status_code == 401

    def test_non_member_gets_404(self, stranger, company, corps):
        body = {"selection": {"all": True}, "changes": {"segment": "x"}}
        assert post(stranger, company, "update", body).status_code == 404
        assert post(stranger, company, "delete", {"selection": {"all": True}}).status_code == 404

    def test_member_can_do_it(self, team, make_api_client, company, corps):
        client = make_api_client(team["member"].user)
        body = {"selection": {"ids": [corps[0].pk]}, "changes": {"segment": "x"}}
        assert post(client, company, "update", body).status_code == 200
        body = {"selection": {"ids": [corps[1].pk]}}
        assert post(client, company, "delete", body).json() == {"count": 1}

    def test_foreign_company_corporation_is_404(
        self, owner_client, company, make_user, make_membership
    ):
        owner = make_membership(
            make_user("globex@example.com"), Company.objects.create(name="Globex"), Role.OWNER
        )
        secret = services.create_corporation(actor=owner, name="Wagner Vinicius Ltda")
        body = {"selection": {"ids": [secret.pk]}}
        assert post(owner_client, company, "delete", body).status_code == 404
        assert Corporation.objects.filter(pk=secret.pk).exists()


class TestValidation:
    @pytest.mark.parametrize(
        "selection",
        [
            {},
            {"ids": []},
            {"all": False},
            {"ids": [1], "all": True},
            {"ids": [1], "search": "x"},
            {"ids": [1], "exclude_ids": [2]},
        ],
    )
    def test_bad_selection_is_422(self, owner_client, company, selection):
        assert post(owner_client, company, "delete", {"selection": selection}).status_code == 422

    @pytest.mark.parametrize(
        "changes", [{}, {"tags": None}, {"segment": None}, {"state": None}, {"name": "x"}]
    )
    def test_bad_changes(self, owner_client, company, corps, changes):
        body = {"selection": {"all": True}, "changes": changes}
        assert post(owner_client, company, "update", body).status_code == 422

    @pytest.mark.parametrize("changes", [{"owner_id": 0}, {"state": "ZZ"}, {"zip_code": "123"}])
    def test_service_errors_are_422(self, owner_client, company, corps, changes):
        body = {"selection": {"all": True}, "changes": changes}
        assert post(owner_client, company, "update", body).status_code == 422


class TestWorks:
    def test_update_by_ids(self, owner_client, team, company, corps):
        owner_id = team["member"].user_id
        body = {"selection": {"ids": [corps[0].pk]}, "changes": {"owner_id": owner_id}}
        response = post(owner_client, company, "update", body)
        assert (response.status_code, response.json()) == (200, {"count": 1})
        assert Corporation.objects.get(pk=corps[0].pk).owner_id == owner_id

    def test_update_all_with_search_matches_the_list(self, owner_client, company, corps):
        base = f"/api/companies/{company.pk}/corporations"
        listed = owner_client.get(base, {"search": "alpha"}).json()
        selection = {"all": True, "search": "a", "exclude_ids": [corps[1].pk]}
        body = {"selection": selection, "changes": {"tags": {"mode": "add", "ids": []}}}
        assert post(owner_client, company, "update", body).json() == {"count": 2}
        selection = {"all": True, "search": "alpha"}
        body = {"selection": selection, "changes": {"owner_id": None}}
        assert post(owner_client, company, "update", body).json() == {"count": listed["count"]}
        assert Corporation.objects.filter(owner__isnull=True).count() == 1

    def test_delete_all_minus_excluded(self, owner_client, company, corps):
        body = {"selection": {"all": True, "exclude_ids": [corps[2].pk]}}
        assert post(owner_client, company, "delete", body).json() == {"count": 2}
        assert list(Corporation.objects.values_list("pk", flat=True)) == [corps[2].pk]
