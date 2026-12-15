import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from app.companies.models import Company, Role
from app.pipelines import services
from app.pipelines.models import Pipeline

pytestmark = pytest.mark.django_db


@pytest.fixture
def spare(team):
    """A second pipeline, so tests can delete `pipeline` (the last one can't go)."""
    return services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])


JSON = "application/json"
MANAGERS = ["owner", "admin"]


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/pipelines"


def detail_url(company, pipeline) -> str:
    return f"{list_url(company)}/{pipeline.pk}"


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def pipeline(team):
    return services.create_pipeline(
        actor=team["owner"], name="Sales", stages=["Lead", "Qualified", "Won"]
    )


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def other_pipeline(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    return globex, services.create_pipeline(actor=owner, name="Secret", stages=["A"])


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_list_and_create_need_a_token(self, client, company, method):
        assert getattr(client, method)(list_url(company)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, pipeline, method):
        assert getattr(client, method)(detail_url(company, pipeline)).status_code == 401


class TestList:
    def test_member_can_read_with_nested_stages(self, as_, company, pipeline):
        response = as_("member").get(list_url(company))
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 1
        item = body["results"][0]
        assert set(item) == {"id", "name", "stages", "created_at", "updated_at"}
        assert item["name"] == "Sales"
        assert [s["name"] for s in item["stages"]] == ["Lead", "Qualified", "Won"]
        assert [s["position"] for s in item["stages"]] == [0, 1, 2]
        assert set(item["stages"][0]) == {
            "id",
            "pipeline_id",
            "name",
            "position",
            "probability",
            "rotting_days",
            "created_at",
            "updated_at",
        }

    def test_non_member_gets_404(self, stranger, company):
        assert stranger.get(list_url(company)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, other_pipeline):
        assert as_("owner").get(list_url(company)).json()["count"] == 0

    def test_deleted_are_hidden(self, as_, company, pipeline, spare):
        as_("owner").delete(detail_url(company, pipeline))
        assert as_("owner").get(list_url(company)).json()["count"] == 1

    def test_pagination(self, as_, team, company):
        for i in range(3):
            services.create_pipeline(actor=team["owner"], name=f"P{i}", stages=["S"])
        body = as_("owner").get(list_url(company), {"page_size": 2}).json()
        assert body["count"] == 3
        assert len(body["results"]) == 2
        assert body["next"] is not None
        page2 = as_("owner").get(list_url(company), {"page_size": 2, "page": 2}).json()
        assert [p["name"] for p in page2["results"]] == ["P2"]

    def test_search(self, as_, team, company, pipeline):
        services.create_pipeline(actor=team["owner"], name="Support", stages=["S"])
        results = as_("owner").get(list_url(company), {"search": "supp"}).json()["results"]
        assert [p["name"] for p in results] == ["Support"]

    def test_ordering(self, as_, team, company, pipeline):
        services.create_pipeline(actor=team["owner"], name="alpha", stages=["S"])
        services.create_pipeline(actor=team["owner"], name="Zeta", stages=["S"])
        names = lambda q: [  # noqa: E731
            p["name"] for p in as_("owner").get(list_url(company), q).json()["results"]
        ]
        assert names({}) == ["alpha", "Sales", "Zeta"]  # case-insensitive default
        assert names({"ordering": "-name"}) == ["Zeta", "Sales", "alpha"]
        assert names({"ordering": "-created_at"}) == ["Zeta", "alpha", "Sales"]

    def test_query_count_does_not_grow_with_pipelines(self, as_, team, company, pipeline):
        client = as_("owner")
        client.get(list_url(company))  # warm up
        with CaptureQueriesContext(connection) as before:
            client.get(list_url(company))
        for i in range(5):
            services.create_pipeline(actor=team["owner"], name=f"P{i}", stages=["A", "B"])
        with CaptureQueriesContext(connection) as after:
            client.get(list_url(company))
        assert len(after) == len(before)


class TestCreate:
    def payload(self, **extra):
        return {"name": "  Support ", "stages": [" Open", "Closed "], **extra}

    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, role, spare):
        response = as_(role).post(list_url(company), self.payload(), content_type=JSON)
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Support"
        assert [s["name"] for s in body["stages"]] == ["Open", "Closed"]
        assert [s["position"] for s in body["stages"]] == [0, 1]

    def test_member_is_forbidden(self, as_, company):
        response = as_("member").post(list_url(company), self.payload(), content_type=JSON)
        assert response.status_code == 403
        assert not Pipeline.objects.exists()

    def test_non_member_gets_404(self, stranger, company):
        assert (
            stranger.post(list_url(company), self.payload(), content_type=JSON).status_code == 404
        )

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": "  ", "stages": ["A"]},
            {"name": "X", "stages": []},
            {"name": "X"},
            {"name": "X", "stages": [" "]},
            {"name": "x" * 101, "stages": ["A"]},
        ],
    )
    def test_invalid_input_is_422(self, as_, company, payload):
        assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422

    def test_duplicate_name_is_409(self, as_, company, pipeline):
        response = as_("owner").post(
            list_url(company), {"name": "Sales", "stages": ["A"]}, content_type=JSON
        )
        assert response.status_code == 409
        assert "already exists" in response.json()["detail"]


class TestDetail:
    def test_member_can_read(self, as_, company, pipeline):
        response = as_("member").get(detail_url(company, pipeline))
        assert response.status_code == 200
        assert response.json()["id"] == pipeline.pk
        assert len(response.json()["stages"]) == 3

    def test_non_member_gets_404(self, stranger, company, pipeline):
        assert stranger.get(detail_url(company, pipeline)).status_code == 404

    def test_other_company_pipeline_is_404(self, as_, company, other_pipeline):
        _, secret = other_pipeline
        assert as_("owner").get(detail_url(company, secret)).status_code == 404

    def test_other_company_url_is_404(self, as_, pipeline, other_pipeline):
        globex, _ = other_pipeline
        assert as_("owner").get(detail_url(globex, pipeline)).status_code == 404


class TestUpdate:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, pipeline, role):
        response = as_(role).patch(
            detail_url(company, pipeline), {"name": " Renamed "}, content_type=JSON
        )
        assert response.status_code == 200
        body = response.json()
        assert body["name"] == "Renamed"
        assert len(body["stages"]) == 3

    def test_member_is_forbidden(self, as_, company, pipeline):
        response = as_("member").patch(
            detail_url(company, pipeline), {"name": "X"}, content_type=JSON
        )
        assert response.status_code == 403

    @pytest.mark.parametrize("payload", [{}, {"name": ""}, {"name": None}])
    def test_invalid_input_is_422(self, as_, company, pipeline, payload):
        response = as_("owner").patch(detail_url(company, pipeline), payload, content_type=JSON)
        assert response.status_code == 422

    def test_duplicate_name_is_409(self, as_, team, company, pipeline):
        other = services.create_pipeline(actor=team["owner"], name="Other", stages=["S"])
        response = as_("owner").patch(
            detail_url(company, other), {"name": "Sales"}, content_type=JSON
        )
        assert response.status_code == 409

    def test_other_tenant_is_404(self, as_, company, other_pipeline, stranger):
        _, secret = other_pipeline
        response = as_("owner").patch(detail_url(company, secret), {"name": "X"}, content_type=JSON)
        assert response.status_code == 404
        assert (
            stranger.patch(
                detail_url(company, secret), {"name": "X"}, content_type=JSON
            ).status_code
            == 404
        )


class TestDelete:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, pipeline, role, spare):
        response = as_(role).delete(detail_url(company, pipeline))
        assert response.status_code == 204
        assert as_("owner").get(detail_url(company, pipeline)).status_code == 404

    def test_member_is_forbidden(self, as_, company, pipeline):
        assert as_("member").delete(detail_url(company, pipeline)).status_code == 403
        assert Pipeline.objects.filter(pk=pipeline.pk).exists()

    def test_other_tenant_is_404(self, as_, company, other_pipeline, stranger):
        globex, secret = other_pipeline
        assert as_("owner").delete(detail_url(company, secret)).status_code == 404
        assert stranger.delete(detail_url(globex, secret)).status_code == 404
        assert Pipeline.objects.filter(pk=secret.pk).exists()


class TestDuplicate:
    def url(self, company, pipeline) -> str:
        return f"{detail_url(company, pipeline)}/duplicate"

    def test_needs_a_token(self, client, company, pipeline):
        assert client.post(self.url(company, pipeline)).status_code == 401

    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, pipeline, role):
        response = as_(role).post(self.url(company, pipeline))
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Sales (cópia)"
        assert [s["name"] for s in body["stages"]] == ["Lead", "Qualified", "Won"]
        assert body["id"] != pipeline.pk

    def test_member_is_forbidden(self, as_, company, pipeline):
        assert as_("member").post(self.url(company, pipeline)).status_code == 403

    def test_non_member_and_unknown_are_404(self, stranger, as_, company, pipeline):
        assert stranger.post(self.url(company, pipeline)).status_code == 404
        assert as_("owner").post(f"{list_url(company)}/999999/duplicate").status_code == 404


def test_deleting_the_only_pipeline_is_409(as_, company, pipeline):
    response = as_("owner").delete(detail_url(company, pipeline))
    assert response.status_code == 409
    assert response.json() == {"detail": "A company must have at least one pipeline."}
