import pytest

from app.corporations import services as corp_services
from app.customfields import services as field_services
from app.deals import services as deal_services
from app.people import services as people_services
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db

JSON = "application/json"


@pytest.fixture
def owner_client(team, make_api_client):
    return make_api_client(team["owner"].user)


@pytest.fixture
def records(team, company):
    """entity -> (list url, a record)."""
    owner = team["owner"]
    person = people_services.create_person(actor=owner, name="Wagner Vinicius")
    corp = corp_services.create_corporation(actor=owner, name="Wagner Vinicius")
    pipeline = pipeline_services.create_pipeline(actor=owner, name="Sales", stages=["New"])
    deal = deal_services.create_deal(
        actor=owner,
        name="Wagner Vinicius",
        pipeline_id=pipeline.pk,
        stage_id=pipeline.stages.first().pk,
        person_id=person.pk,
    )
    base = f"/api/companies/{company.pk}"
    return {
        "person": (f"{base}/people", person, {"name": "Wagner Vinicius"}),
        "corporation": (f"{base}/corporations", corp, {"name": "Wagner Vinicius"}),
        "deal": (
            f"{base}/deals",
            deal,
            {
                "name": "Wagner Vinicius",
                "pipeline_id": pipeline.pk,
                "stage_id": pipeline.stages.first().pk,
                "person_id": person.pk,
            },
        ),
    }


@pytest.mark.parametrize("entity", ["person", "corporation", "deal"])
def test_custom_fields_over_http(team, owner_client, records, entity):
    f = field_services.create_field(
        actor=team["owner"], entity=entity, name="Source", field_type="text"
    )
    url, record, create_body = records[entity]
    detail = f"{url}/{record.pk}"
    assert owner_client.get(detail).json()["custom_fields"] == {}

    created = owner_client.post(
        url, {**create_body, "custom_fields": {f.key: "web"}}, content_type=JSON
    )
    assert (created.status_code, created.json()["custom_fields"]) == (201, {f.key: "web"})

    patched = owner_client.patch(detail, {"custom_fields": {f.key: "ads"}}, content_type=JSON)
    assert (patched.status_code, patched.json()["custom_fields"]) == (200, {f.key: "ads"})
    cleared = owner_client.patch(detail, {"custom_fields": {f.key: ""}}, content_type=JSON)
    assert cleared.json()["custom_fields"] == {}

    bad = {"custom_fields": {"nope": "x"}}
    assert owner_client.patch(detail, bad, content_type=JSON).status_code == 422
    assert owner_client.post(url, {**create_body, **bad}, content_type=JSON).status_code == 422
    assert owner_client.patch(detail, {"custom_fields": None}, content_type=JSON).status_code == 422

    bulk = {"selection": {"ids": [record.pk]}, "changes": {"custom_fields": {f.key: "bulk"}}}
    response = owner_client.post(f"{url}/bulk-update", bulk, content_type=JSON)
    assert (response.status_code, response.json()) == (200, {"count": 1})
    assert owner_client.get(detail).json()["custom_fields"] == {f.key: "bulk"}
    bad_bulk = {"selection": {"ids": [record.pk]}, "changes": {"custom_fields": None}}
    assert owner_client.post(f"{url}/bulk-update", bad_bulk, content_type=JSON).status_code == 422
    bad_bulk["changes"]["custom_fields"] = {f.key: "x" * 300}
    assert owner_client.post(f"{url}/bulk-update", bad_bulk, content_type=JSON).status_code == 422
