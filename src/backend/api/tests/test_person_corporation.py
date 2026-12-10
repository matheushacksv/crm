import pytest

from app.corporations import services as corporations
from app.people import services as people

pytestmark = pytest.mark.django_db

JSON = "application/json"


@pytest.fixture
def owner_client(team, make_api_client):
    return make_api_client(team["owner"].user)


@pytest.fixture
def corp(team):
    return corporations.create_corporation(actor=team["owner"], name="Acme")


def base(company) -> str:
    return f"/api/companies/{company.pk}"


def test_create_patch_and_output(owner_client, company, corp):
    url = f"{base(company)}/people"
    created = owner_client.post(
        url, {"name": "Ana", "corporation_id": corp.pk}, content_type=JSON
    ).json()
    assert created["corporation_id"] == corp.pk
    detail = f"{url}/{created['id']}"
    unlinked = owner_client.patch(detail, {"corporation_id": None}, content_type=JSON).json()
    assert unlinked["corporation_id"] is None
    relinked = owner_client.patch(detail, {"corporation_id": corp.pk}, content_type=JSON).json()
    assert relinked["corporation_id"] == corp.pk


def test_unknown_corporation_is_422(owner_client, company):
    url = f"{base(company)}/people"
    response = owner_client.post(url, {"name": "Ana", "corporation_id": 999999}, content_type=JSON)
    assert response.status_code == 422


def test_filter_by_corporation(owner_client, team, company, corp):
    people.create_person(actor=team["owner"], name="Linked", corporation_id=corp.pk)
    people.create_person(actor=team["owner"], name="Free")
    body = owner_client.get(f"{base(company)}/people", {"corporation_id": corp.pk}).json()
    assert [p["name"] for p in body["results"]] == ["Linked"]


def test_people_count_in_output_and_ordering(owner_client, team, company, corp):
    empty = corporations.create_corporation(actor=team["owner"], name="Zzz")
    for name in ("A", "B"):
        people.create_person(actor=team["owner"], name=name, corporation_id=corp.pk)
    url = f"{base(company)}/corporations"
    assert owner_client.get(f"{url}/{corp.pk}").json()["people_count"] == 2
    ordered = owner_client.get(url, {"ordering": "-people_count"}).json()["results"]
    assert [(c["id"], c["people_count"]) for c in ordered] == [(corp.pk, 2), (empty.pk, 0)]


def test_delete_corporation_cascades_to_people_without_open_deals(
    owner_client, team, company, corp
):
    from app.people.models import Person

    busy = people.create_person(actor=team["owner"], name="Busy", corporation_id=corp.pk)
    Person.objects.filter(pk=busy.pk).update(open_deals_count=1)
    idle = people.create_person(actor=team["owner"], name="Idle", corporation_id=corp.pk)

    assert owner_client.delete(f"{base(company)}/corporations/{corp.pk}").status_code == 204

    assert owner_client.get(f"{base(company)}/people/{idle.pk}").status_code == 404
    kept = owner_client.get(f"{base(company)}/people/{busy.pk}")
    assert kept.status_code == 200
    assert kept.json()["corporation_id"] is None
