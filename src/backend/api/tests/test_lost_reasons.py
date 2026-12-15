import pytest

from app.deals import services

pytestmark = pytest.mark.django_db


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/lost-reasons"


@pytest.fixture(autouse=True)
def reasons(company):
    services.create_default_lost_reasons(company)


def test_needs_a_token(client, company):
    assert client.get(list_url(company)).status_code == 401


@pytest.mark.parametrize("role", ["owner", "admin", "member"])
def test_every_role_lists_the_defaults(team, company, make_api_client, role):
    response = make_api_client(team[role].user).get(list_url(company))
    assert response.status_code == 200
    body = response.json()
    assert [r["name"] for r in body] == list(services.DEFAULT_LOST_REASONS)
    assert set(body[0]) == {"id", "name"}


def test_non_member_gets_404(company, make_user, make_api_client):
    stranger = make_api_client(make_user("stranger@example.com"))
    assert stranger.get(list_url(company)).status_code == 404
