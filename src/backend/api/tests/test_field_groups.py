import pytest

from app.companies.models import Company, Role
from app.customfields import services

pytestmark = pytest.mark.django_db

JSON = "application/json"
SHAPE = {"id", "entity", "name", "position", "created_at", "updated_at"}


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/custom-field-groups"


def detail_url(company, group) -> str:
    return f"{list_url(company)}/{group.pk}"


def make(actor, name="Contact", entity="person"):
    return services.create_group(actor=actor, entity=entity, name=name)


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def group(team):
    return make(team["owner"])


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def other_group(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    return make(make_membership(make_user("globex@example.com"), globex, Role.OWNER), "Secret")


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post", "put"])
    def test_needs_a_token(self, client, company, method):
        url = list_url(company) + ("/order" if method == "put" else "")
        assert getattr(client, method)(url).status_code == 401

    @pytest.mark.parametrize("method", ["patch", "delete"])
    def test_detail_needs_a_token(self, client, company, group, method):
        assert getattr(client, method)(detail_url(company, group)).status_code == 401


class TestList:
    def test_member_reads_with_shape_and_filter(self, as_, team, company, group):
        make(team["owner"], "Deal block", entity="deal")
        body = as_("member").get(list_url(company)).json()
        assert body["count"] == 2
        assert set(body["results"][0]) == SHAPE
        filtered = as_("member").get(list_url(company), {"entity": "deal"}).json()
        assert [g["name"] for g in filtered["results"]] == ["Deal block"]
        assert as_("owner").get(list_url(company), {"entity": "nope"}).status_code == 422

    def test_non_member_404(self, stranger, company):
        assert stranger.get(list_url(company)).status_code == 404

    def test_no_leak(self, as_, company, other_group):
        assert as_("owner").get(list_url(company)).json()["count"] == 0


class TestWrite:
    @pytest.mark.parametrize("role", ["owner", "admin"])
    def test_create(self, as_, company, role):
        response = as_(role).post(
            list_url(company), {"entity": "deal", "name": " Block "}, content_type=JSON
        )
        assert response.status_code == 201
        body = response.json()
        assert set(body) == SHAPE
        assert (body["name"], body["position"]) == ("Block", 0)

    def test_member_403(self, as_, company, group):
        member = as_("member")
        assert (
            member.post(
                list_url(company), {"entity": "deal", "name": "X"}, content_type=JSON
            ).status_code
            == 403
        )
        assert (
            member.patch(detail_url(company, group), {"name": "X"}, content_type=JSON).status_code
            == 403
        )
        order = {"entity": "person", "group_ids": [group.pk]}
        assert member.put(f"{list_url(company)}/order", order, content_type=JSON).status_code == 403
        assert member.delete(detail_url(company, group)).status_code == 403

    @pytest.mark.parametrize(
        "payload",
        [{"entity": "nope", "name": "X"}, {"entity": "deal", "name": ""}, {"entity": "deal"}],
    )
    def test_create_invalid_422(self, as_, company, payload):
        assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422

    def test_duplicate_409(self, as_, company, group):
        response = as_("owner").post(
            list_url(company), {"entity": "person", "name": "contact"}, content_type=JSON
        )
        assert response.status_code == 409

    def test_update(self, as_, company, group):
        response = as_("admin").patch(
            detail_url(company, group), {"name": "New"}, content_type=JSON
        )
        assert response.status_code == 200
        assert response.json()["name"] == "New"
        bad = as_("admin").patch(detail_url(company, group), {"name": ""}, content_type=JSON)
        assert bad.status_code == 422

    def test_reorder(self, as_, team, company, group):
        second = make(team["owner"], "Second")
        response = as_("owner").put(
            f"{list_url(company)}/order",
            {"entity": "person", "group_ids": [second.pk, group.pk]},
            content_type=JSON,
        )
        assert [g["name"] for g in response.json()] == ["Second", "Contact"]
        bad = as_("owner").put(
            f"{list_url(company)}/order",
            {"entity": "person", "group_ids": [group.pk]},
            content_type=JSON,
        )
        assert bad.status_code == 422

    def test_delete_ungroups_fields(self, as_, team, company, group):
        field = services.create_field(
            actor=team["owner"], entity="person", name="S", field_type="text", group_id=group.pk
        )
        assert as_("owner").delete(detail_url(company, group)).status_code == 204
        assert as_("owner").get(list_url(company)).json()["count"] == 0
        url = f"/api/companies/{company.pk}/custom-fields/{field.pk}"
        assert as_("owner").get(url).json()["group_id"] is None

    def test_other_tenant_404(self, as_, company, other_group):
        owner = as_("owner")
        assert (
            owner.patch(
                detail_url(company, other_group), {"name": "X"}, content_type=JSON
            ).status_code
            == 404
        )
        assert owner.delete(detail_url(company, other_group)).status_code == 404


class TestFieldGroupId:
    def fields_url(self, company):
        return f"/api/companies/{company.pk}/custom-fields"

    def test_create_patch_and_clear(self, as_, company, group):
        owner = as_("owner")
        body = {"entity": "person", "name": "S", "field_type": "text", "group_id": group.pk}
        created = owner.post(self.fields_url(company), body, content_type=JSON)
        assert created.status_code == 201
        assert created.json()["group_id"] == group.pk
        url = f"{self.fields_url(company)}/{created.json()['id']}"
        cleared = owner.patch(url, {"group_id": None}, content_type=JSON)
        assert cleared.json()["group_id"] is None
        again = owner.patch(url, {"group_id": group.pk}, content_type=JSON)
        assert again.json()["group_id"] == group.pk

    def test_unknown_group_422(self, as_, company, other_group):
        body = {"entity": "person", "name": "S", "field_type": "text", "group_id": other_group.pk}
        assert (
            as_("owner").post(self.fields_url(company), body, content_type=JSON).status_code == 422
        )
