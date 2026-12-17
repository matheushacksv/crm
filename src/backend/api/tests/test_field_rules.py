"""HTTP tests for important / required stages (custom and standard deal fields)."""

import pytest

from app.companies.models import Company, Role
from app.customfields import services
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db

JSON = "application/json"
KEYS = ["value", "person", "corporation", "owner", "tags"]


def standard_url(company, key=None) -> str:
    base = f"/api/companies/{company.pk}/custom-fields/standard"
    return f"{base}/{key}" if key else base


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def stages(team):
    pipeline = pipeline_services.create_pipeline(
        actor=team["owner"], name="Sales", stages=["New", "Won it"]
    )
    return list(pipeline.stages.all())


@pytest.fixture
def other_stage(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    return pipeline_services.create_pipeline(actor=owner, name="T", stages=["X"]).stages.get()


class TestStandardList:
    def test_needs_a_token(self, client, company):
        assert client.get(standard_url(company)).status_code == 401

    def test_other_tenant_is_404(self, make_user, make_api_client, company):
        stranger = make_api_client(make_user("s@example.com"))
        assert stranger.get(standard_url(company)).status_code == 404

    def test_member_reads_all_five_in_order(self, as_, company):
        response = as_("member").get(standard_url(company))
        assert response.status_code == 200
        assert response.json() == [
            {"key": key, "is_important": False, "required_stage_ids": []} for key in KEYS
        ]


class TestStandardUpdate:
    def test_needs_a_token(self, client, company):
        assert (
            client.patch(standard_url(company, "value"), {}, content_type=JSON).status_code == 401
        )

    @pytest.mark.parametrize("role", ["owner", "admin"])
    def test_managers_update(self, as_, company, stages, role):
        response = as_(role).patch(
            standard_url(company, "person"),
            {"is_important": True, "required_stage_ids": [stages[1].pk]},
            content_type=JSON,
        )
        assert response.status_code == 200
        assert response.json() == {
            "key": "person",
            "is_important": True,
            "required_stage_ids": [stages[1].pk],
        }
        listed = as_("member").get(standard_url(company)).json()
        assert listed[1]["is_important"] is True

    def test_member_is_forbidden(self, as_, company):
        response = as_("member").patch(
            standard_url(company, "value"), {"is_important": True}, content_type=JSON
        )
        assert response.status_code == 403

    def test_other_tenant_is_404(self, make_user, make_api_client, company):
        stranger = make_api_client(make_user("s@example.com"))
        response = stranger.patch(
            standard_url(company, "value"), {"is_important": True}, content_type=JSON
        )
        assert response.status_code == 404

    @pytest.mark.parametrize(
        ("key", "body"),
        [
            ("nope", {"is_important": True}),
            ("value", {}),
            ("value", {"is_important": None}),
            ("value", {"required_stage_ids": None}),
            ("value", {"other": 1}),
            ("value", {"required_stage_ids": ["a"]}),
        ],
    )
    def test_invalid_is_422(self, as_, company, key, body):
        response = as_("owner").patch(standard_url(company, key), body, content_type=JSON)
        assert response.status_code == 422

    def test_foreign_stage_is_422(self, as_, company, other_stage):
        response = as_("owner").patch(
            standard_url(company, "value"),
            {"required_stage_ids": [other_stage.pk]},
            content_type=JSON,
        )
        assert response.status_code == 422
        assert response.json()["detail"] == "Unknown stage."


class TestCustomFieldRules:
    def test_create_and_patch_with_stage_ids(self, as_, company, stages):
        base = f"/api/companies/{company.pk}/custom-fields"
        response = as_("owner").post(
            base,
            {
                "entity": "deal",
                "name": "Budget",
                "field_type": "text",
                "is_important": True,
                "required_stage_ids": [stages[1].pk, stages[0].pk],
            },
            content_type=JSON,
        )
        assert response.status_code == 201
        body = response.json()
        assert body["is_important"] is True
        assert body["required_stage_ids"] == sorted([stages[0].pk, stages[1].pk])
        response = as_("admin").patch(
            f"{base}/{body['id']}", {"required_stage_ids": [stages[1].pk]}, content_type=JSON
        )
        assert response.json()["required_stage_ids"] == [stages[1].pk]

    def test_person_field_rejects_rules(self, as_, company, stages):
        response = as_("owner").post(
            f"/api/companies/{company.pk}/custom-fields",
            {"entity": "person", "name": "X", "field_type": "text", "is_important": True},
            content_type=JSON,
        )
        assert response.status_code == 422


class TestDealMoveBlocked:
    def test_move_is_422_with_message(self, as_, team, company, stages):
        from app.people import services as people_services

        services.update_standard_field(
            actor=team["owner"], key="value", required_stage_ids=[stages[1].pk]
        )
        person = people_services.create_person(actor=team["owner"], name="Wagner Vinicius")
        client = as_("owner")
        base = f"/api/companies/{company.pk}/deals"
        created = client.post(
            base,
            {
                "name": "d",
                "pipeline_id": stages[0].pipeline_id,
                "stage_id": stages[0].pk,
                "person_id": person.pk,
            },
            content_type=JSON,
        )
        assert created.status_code == 201
        url = f"{base}/{created.json()['id']}"
        blocked = client.patch(url, {"stage_id": stages[1].pk}, content_type=JSON)
        assert blocked.status_code == 422
        assert blocked.json()["detail"] == "Fill in the required fields for this stage: Value."
        ok = client.patch(url, {"stage_id": stages[1].pk, "value": "5"}, content_type=JSON)
        assert ok.status_code == 200
