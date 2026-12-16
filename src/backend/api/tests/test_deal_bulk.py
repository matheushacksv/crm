import pytest

from app.companies.models import Company, Role
from app.deals import services
from app.deals.models import Deal
from app.people import services as people_services
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db

JSON = "application/json"


def url(company, action) -> str:
    return f"/api/companies/{company.pk}/deals/bulk-{action}"


@pytest.fixture
def owner_client(team, make_api_client):
    return make_api_client(team["owner"].user)


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def deals(team):
    actor = team["owner"]
    pipeline = pipeline_services.create_pipeline(actor=actor, name="Sales", stages=["New", "Won"])
    person = people_services.create_person(actor=actor, name="Wagner Vinicius")
    return [
        services.create_deal(
            actor=actor,
            name=name,
            pipeline_id=pipeline.pk,
            stage_id=pipeline.stages.first().pk,
            person_id=person.pk,
        )
        for name in ("Wagner Vinicius alpha", "Wagner Vinicius beta", "Gamma")
    ]


def post(client, company, action, body):
    return client.post(url(company, action), body, content_type=JSON)


class TestAuth:
    @pytest.mark.parametrize("action", ["update", "delete"])
    def test_needs_a_token(self, client, company, action):
        assert client.post(url(company, action)).status_code == 401

    def test_non_member_gets_404(self, stranger, company, deals):
        body = {"selection": {"all": True}, "changes": {"value": "1"}}
        assert post(stranger, company, "update", body).status_code == 404
        assert post(stranger, company, "delete", {"selection": {"all": True}}).status_code == 404

    def test_foreign_company_deal_is_404(self, owner_client, company, make_user, make_membership):
        globex = Company.objects.create(name="Globex")
        owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
        pipeline = pipeline_services.create_pipeline(actor=owner, name="Theirs", stages=["A"])
        eve = people_services.create_person(actor=owner, name="Eve")
        secret = services.create_deal(
            actor=owner, name="Secret", pipeline_id=pipeline.pk,
            stage_id=pipeline.stages.first().pk, person_id=eve.pk,
        )  # fmt: skip
        body = {"selection": {"ids": [secret.pk]}}
        assert post(owner_client, company, "delete", body).status_code == 404
        assert Deal.objects.filter(pk=secret.pk).exists()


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

    @pytest.mark.parametrize("changes", [{}, {"value": None}, {"name": "x"}])
    def test_bad_changes(self, owner_client, company, deals, changes):
        body = {"selection": {"all": True}, "changes": changes}
        response = post(owner_client, company, "update", body)
        # `name` is not a bulk field: unknown keys are ignored, leaving no change at all.
        assert response.status_code == 422

    def test_service_errors_are_422(self, owner_client, company, deals):
        body = {"selection": {"all": True}, "changes": {"stage_id": 0}}
        assert post(owner_client, company, "update", body).status_code == 422


class TestWorks:
    def test_update_by_ids(self, owner_client, company, deals):
        body = {"selection": {"ids": [deals[0].pk]}, "changes": {"value": "7.50"}}
        response = post(owner_client, company, "update", body)
        assert (response.status_code, response.json()) == (200, {"count": 1})
        assert [str(d.value) for d in Deal.objects.order_by("pk")] == ["7.50", "0.00", "0.00"]

    def test_update_all_with_search_matches_the_list(self, owner_client, company, deals):
        listed = owner_client.get(f"/api/companies/{company.pk}/deals", {"search": "alpha"}).json()
        selection = {"all": True, "search": "alpha", "exclude_ids": [deals[1].pk]}
        body = {"selection": selection, "changes": {"tags": {"mode": "add", "ids": []}}}
        assert post(owner_client, company, "update", body).json() == {"count": listed["count"]}

    def test_delete_all_minus_excluded(self, owner_client, company, deals):
        body = {"selection": {"all": True, "exclude_ids": [deals[2].pk]}}
        response = post(owner_client, company, "delete", body)
        assert response.json() == {"count": 2}
        assert list(Deal.objects.values_list("pk", flat=True)) == [deals[2].pk]
