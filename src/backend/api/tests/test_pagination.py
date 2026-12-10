import pytest

from api.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from app.companies.models import Company, Role

pytestmark = pytest.mark.django_db

URL = "/api/companies"


@pytest.fixture
def many_companies(user, make_membership):
    def _make(n: int):
        companies = Company.objects.bulk_create(Company(name=f"Company {i:03d}") for i in range(n))
        for company in companies:
            make_membership(user, company, Role.MEMBER)
        return companies

    return _make


def test_envelope_shape(api_client, many_companies):
    many_companies(1)
    body = api_client.get(URL).json()
    assert set(body) == {"count", "next", "previous", "results"}


def test_default_page_size(api_client, many_companies):
    many_companies(DEFAULT_PAGE_SIZE + 5)
    body = api_client.get(URL).json()
    assert body["count"] == DEFAULT_PAGE_SIZE + 5
    assert len(body["results"]) == DEFAULT_PAGE_SIZE
    assert body["previous"] is None
    assert "page=2" in body["next"]


def test_second_page(api_client, many_companies):
    many_companies(DEFAULT_PAGE_SIZE + 5)
    body = api_client.get(URL, {"page": 2}).json()
    assert len(body["results"]) == 5
    assert body["results"][0]["name"] == f"Company {DEFAULT_PAGE_SIZE:03d}"
    assert body["next"] is None
    assert body["previous"] is not None


def test_custom_page_size(api_client, many_companies):
    many_companies(10)
    body = api_client.get(URL, {"page_size": 3}).json()
    assert len(body["results"]) == 3


@pytest.mark.parametrize(
    "params", [{"page": 0}, {"page_size": 0}, {"page_size": MAX_PAGE_SIZE + 1}]
)
def test_rejects_invalid_params(api_client, params):
    assert api_client.get(URL, params).status_code == 422


def test_page_beyond_last_returns_404(api_client, many_companies):
    many_companies(3)
    assert api_client.get(URL, {"page": 5}).status_code == 404


def test_members_list_is_paginated(make_api_client, team, company):
    body = (
        make_api_client(team["owner"].user)
        .get(f"/api/companies/{company.pk}/members", {"page_size": 2})
        .json()
    )
    assert body["count"] == 5
    assert len(body["results"]) == 2
