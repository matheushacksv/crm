import pytest

from app.companies.models import Company, Role
from app.deals import services
from app.deals.models import LostReason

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
    assert set(body[0]) == {"id", "name", "is_other"}


def test_non_member_gets_404(company, make_user, make_api_client):
    stranger = make_api_client(make_user("stranger@example.com"))
    assert stranger.get(list_url(company)).status_code == 404


# --- management -------------------------------------------------------------


def item_url(company, pk) -> str:
    return f"{list_url(company)}/{pk}"


def post(client, url, body):
    return client.post(url, body, content_type="application/json")


def patch(client, url, body):
    return client.patch(url, body, content_type="application/json")


def test_writes_need_a_token(client, company):
    assert post(client, list_url(company), {"name": "X"}).status_code == 401
    assert client.delete(item_url(company, 1)).status_code == 401


@pytest.mark.parametrize(("role", "ok"), [("owner", True), ("admin", True), ("member", False)])
def test_write_roles(team, company, make_api_client, role, ok):
    api = make_api_client(team[role].user)
    reason = LostReason.objects.get(company=company, name="Preço")
    created = post(api, list_url(company), {"name": "  novo  motivo"})
    renamed = patch(api, item_url(company, reason.pk), {"name": "Caro"})
    ids = [r["id"] for r in api.get(list_url(company)).json()]
    reordered = api.put(
        f"{list_url(company)}/order",
        {"reason_ids": ids[::-1]},
        content_type="application/json",
    )
    deleted = api.delete(item_url(company, reason.pk))
    statuses = [
        created.status_code,
        renamed.status_code,
        reordered.status_code,
        deleted.status_code,
    ]
    assert statuses == ([201, 200, 200, 204] if ok else [403] * 4)
    if ok:
        assert created.json() == {
            "id": created.json()["id"],
            "name": "Novo motivo",
            "is_other": False,
        }
        assert renamed.json()["name"] == "Caro"
        assert reordered.json()[-1]["is_other"] is True


def test_other_tenant_gets_404(company, make_user, make_api_client):
    stranger = make_api_client(make_user("stranger@example.com"))
    assert post(stranger, list_url(company), {"name": "X"}).status_code == 404
    assert stranger.delete(item_url(company, 1)).status_code == 404


def test_foreign_reason_id_is_404(team, make_user, make_membership, make_api_client):
    globex = Company.objects.create(name="Globex")
    g_owner = make_membership(make_user("g@example.com"), globex, Role.OWNER)
    theirs = LostReason.objects.create(company=globex, name="Theirs")
    api = make_api_client(team["owner"].user)
    company = team["owner"].company
    assert patch(api, item_url(company, theirs.pk), {"name": "X"}).status_code == 404
    assert api.delete(item_url(company, theirs.pk)).status_code == 404
    assert g_owner.company == globex


def test_invalid_input_and_conflicts(team, company, make_api_client):
    api = make_api_client(team["owner"].user)
    assert post(api, list_url(company), {"name": "  "}).status_code == 422
    assert post(api, list_url(company), {"name": "x" * 256}).status_code == 422
    assert post(api, list_url(company), {"name": "preço"}).status_code == 409
    assert post(api, list_url(company), {"name": "Outros"}).status_code == 422
    outro = LostReason.objects.get(company=company, name="Outro")
    assert patch(api, item_url(company, outro.pk), {"name": "X"}).status_code == 422
    assert api.delete(item_url(company, outro.pk)).status_code == 422
    bad = api.put(
        f"{list_url(company)}/order", {"reason_ids": [1]}, content_type="application/json"
    )
    assert bad.status_code == 422
