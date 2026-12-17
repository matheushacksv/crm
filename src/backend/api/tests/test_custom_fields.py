import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from app.companies.models import Company, Role
from app.customfields import services
from app.customfields.models import FieldDefinition

pytestmark = pytest.mark.django_db

JSON = "application/json"
MANAGERS = ["owner", "admin"]


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/custom-fields"


def detail_url(company, field) -> str:
    return f"{list_url(company)}/{field.pk}"


def make(actor, name="Source", entity="person", field_type="text", **extra):
    return services.create_field(
        actor=actor, entity=entity, name=name, field_type=field_type, **extra
    )


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def field(team):
    return make(team["owner"], "Kind", field_type="single_option", options=["A", "B"])


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def other_field(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    return make(owner, "Secret")


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_list_and_create_need_a_token(self, client, company, method):
        assert getattr(client, method)(list_url(company)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, field, method):
        assert getattr(client, method)(detail_url(company, field)).status_code == 401

    def test_reorder_needs_a_token(self, client, company):
        assert client.put(f"{list_url(company)}/order").status_code == 401


class TestList:
    def test_member_reads_with_shape(self, as_, company, field):
        response = as_("member").get(list_url(company))
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 1
        item = body["results"][0]
        assert set(item) == {
            "id",
            "entity",
            "key",
            "name",
            "field_type",
            "is_important",
            "is_required",
            "all_stages",
            "stage_ids",
            "group_id",
            "position",
            "options",
            "created_at",
            "updated_at",
        }
        assert (item["entity"], item["key"], item["field_type"]) == (
            "person",
            "kind",
            "single_option",
        )
        assert [(o["label"], o["position"]) for o in item["options"]] == [("A", 0), ("B", 1)]
        assert set(item["options"][0]) == {"id", "label", "position"}

    def test_non_member_gets_404(self, stranger, company):
        assert stranger.get(list_url(company)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, other_field):
        assert as_("owner").get(list_url(company)).json()["count"] == 0

    def test_filters(self, as_, team, company, field):
        make(team["owner"], "Budget", entity="deal", field_type="money")
        get = lambda q: [  # noqa: E731
            f["name"] for f in as_("owner").get(list_url(company), q).json()["results"]
        ]
        assert get({"entity": "deal"}) == ["Budget"]
        assert get({"field_type": "single_option"}) == ["Kind"]
        assert get({"entity": "deal", "field_type": "single_option"}) == []
        assert as_("owner").get(list_url(company), {"entity": "nope"}).status_code == 422

    def test_search(self, as_, team, company, field):
        make(team["owner"], "Origem do Lead")
        get = lambda q: [  # noqa: E731
            f["name"] for f in as_("owner").get(list_url(company), q).json()["results"]
        ]
        assert get({"search": "origem"}) == ["Origem do Lead"]
        assert get({"search": "origem_do"}) == ["Origem do Lead"]  # matches the key

    def test_ordering(self, as_, team, company):
        for name in ("beta", "Alpha", "Gamma"):
            make(team["owner"], name)
        get = lambda q: [  # noqa: E731
            f["name"] for f in as_("owner").get(list_url(company), q).json()["results"]
        ]
        assert get({}) == ["beta", "Alpha", "Gamma"]  # position
        assert get({"ordering": "name"}) == ["Alpha", "beta", "Gamma"]
        assert get({"ordering": "-created_at"}) == ["Gamma", "Alpha", "beta"]

    def test_pagination(self, as_, team, company):
        for i in range(3):
            make(team["owner"], f"F{i}")
        body = as_("owner").get(list_url(company), {"page_size": 2}).json()
        assert (body["count"], len(body["results"])) == (3, 2)
        assert body["next"] is not None
        page2 = as_("owner").get(list_url(company), {"page_size": 2, "page": 2}).json()
        assert [f["name"] for f in page2["results"]] == ["F2"]

    def test_query_count_does_not_grow(self, as_, team, company, field):
        client = as_("owner")
        client.get(list_url(company))
        with CaptureQueriesContext(connection) as before:
            client.get(list_url(company))
        for i in range(4):
            make(team["owner"], f"F{i}", field_type="single_option", options=["x", "y"])
        with CaptureQueriesContext(connection) as after:
            client.get(list_url(company))
        assert len(after) == len(before)


class TestCreate:
    def payload(self, **extra):
        return {"entity": "person", "name": " Origem do Lead ", "field_type": "text", **extra}

    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, role):
        response = as_(role).post(list_url(company), self.payload(), content_type=JSON)
        assert response.status_code == 201
        body = response.json()
        assert (body["name"], body["key"], body["is_important"], body["options"]) == (
            "Origem do Lead",
            "origem_do_lead",
            False,
            [],
        )

    def test_with_options(self, as_, company):
        data = self.payload(field_type="multiple_options", options=[" Web ", "Ads"])
        response = as_("owner").post(list_url(company), data, content_type=JSON)
        assert [o["label"] for o in response.json()["options"]] == ["Web", "Ads"]

    def test_member_is_forbidden(self, as_, company):
        response = as_("member").post(list_url(company), self.payload(), content_type=JSON)
        assert response.status_code == 403
        assert not FieldDefinition.objects.exists()

    def test_non_member_gets_404(self, stranger, company):
        assert (
            stranger.post(list_url(company), self.payload(), content_type=JSON).status_code == 404
        )

    def test_duplicate_name_is_409(self, as_, company, field):
        data = self.payload(name="kind", field_type="single_option", options=["x"])
        assert as_("owner").post(list_url(company), data, content_type=JSON).status_code == 409

    @pytest.mark.parametrize(
        "extra",
        [
            {"name": "  "},
            {"name": "x" * 101},
            {"entity": "nope"},
            {"field_type": "nope"},
            {"field_type": "single_option"},  # needs options
            {"options": ["a"]},  # text takes none
            {"field_type": "single_option", "options": ["a", "A"]},
            {"field_type": "single_option", "options": [" "]},
        ],
    )
    def test_invalid_input_is_422(self, as_, company, extra):
        response = as_("owner").post(list_url(company), self.payload(**extra), content_type=JSON)
        assert response.status_code == 422

    def test_missing_fields_are_422(self, as_, company):
        response = as_("owner").post(list_url(company), {"name": "x"}, content_type=JSON)
        assert response.status_code == 422


class TestDetail:
    def test_member_reads(self, as_, company, field):
        response = as_("member").get(detail_url(company, field))
        assert response.status_code == 200
        assert response.json()["id"] == field.pk

    def test_other_tenant_is_404(self, as_, company, other_field):
        assert as_("owner").get(detail_url(company, other_field)).status_code == 404

    def test_other_company_url_is_404_for_non_member(self, as_, other_field):
        url = detail_url(other_field.company, other_field)
        assert as_("owner").get(url).status_code == 404


class TestUpdate:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, field, role):
        response = as_(role).patch(
            detail_url(company, field),
            {"name": "Type", "is_important": False},
            content_type=JSON,
        )
        assert response.status_code == 200
        body = response.json()
        assert (body["name"], body["is_important"], body["key"]) == ("Type", False, "kind")

    def test_member_is_forbidden(self, as_, company, field):
        response = as_("member").patch(detail_url(company, field), {"name": "X"}, content_type=JSON)
        assert response.status_code == 403

    def test_other_tenant_is_404(self, as_, company, other_field):
        response = as_("owner").patch(
            detail_url(company, other_field), {"name": "X"}, content_type=JSON
        )
        assert response.status_code == 404

    def test_options_diff_returns_fresh_options(self, as_, company, field):
        a, b = field.options.all()
        response = as_("owner").patch(
            detail_url(company, field),
            {"options": [{"id": b.pk, "label": "B2"}, {"label": "C"}, {"id": a.pk, "label": "A"}]},
            content_type=JSON,
        )
        options = response.json()["options"]
        assert [(o["label"], o["position"]) for o in options] == [("B2", 0), ("C", 1), ("A", 2)]
        assert options[0]["id"] == b.pk

    def test_duplicate_name_is_409(self, as_, team, company, field):
        make(team["owner"], "Other")
        response = as_("owner").patch(
            detail_url(company, field), {"name": "other"}, content_type=JSON
        )
        assert response.status_code == 409

    @pytest.mark.parametrize(
        "body",
        [
            {"name": None},
            {"is_important": None},
            {"stage_ids": None},
            {"is_required": None},
            {"all_stages": None},
            {"all_stages": False},
            {"is_important": True},
            {"stage_ids": [999999]},
            {"options": None},
            {"name": ""},
            {"field_type": "text"},
            {"entity": "deal"},
            {"key": "x"},
            {"options": []},
            {"options": [{"id": 999999, "label": "x"}]},
            {"options": [{"label": "x"}, {"label": "X"}]},
        ],
    )
    def test_invalid_input_is_422(self, as_, company, field, body):
        response = as_("owner").patch(detail_url(company, field), body, content_type=JSON)
        assert response.status_code == 422

    def test_options_on_non_option_field_is_422(self, as_, team, company):
        text = make(team["owner"], "Plain")
        response = as_("owner").patch(
            detail_url(company, text), {"options": [{"label": "x"}]}, content_type=JSON
        )
        assert response.status_code == 422


class TestDelete:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, field, role):
        response = as_(role).delete(detail_url(company, field))
        assert response.status_code == 204
        assert FieldDefinition.all_objects.get(pk=field.pk).is_deleted
        assert as_("owner").get(detail_url(company, field)).status_code == 404

    def test_member_is_forbidden(self, as_, company, field):
        assert as_("member").delete(detail_url(company, field)).status_code == 403

    def test_other_tenant_is_404(self, as_, company, other_field):
        assert as_("owner").delete(detail_url(company, other_field)).status_code == 404
        assert FieldDefinition.objects.filter(pk=other_field.pk).exists()


class TestReorder:
    @pytest.fixture
    def three(self, team):
        return [make(team["owner"], name) for name in ("A", "B", "C")]

    def url(self, company):
        return f"{list_url(company)}/order"

    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed_and_route_is_not_shadowed(self, as_, company, three, role):
        a, b, c = three
        response = as_(role).put(
            self.url(company),
            {"entity": "person", "field_ids": [c.pk, b.pk, a.pk]},
            content_type=JSON,
        )
        assert response.status_code == 200
        assert [(f["name"], f["position"]) for f in response.json()] == [
            ("C", 0),
            ("B", 1),
            ("A", 2),
        ]

    def test_member_is_forbidden(self, as_, company, three):
        response = as_("member").put(
            self.url(company),
            {"entity": "person", "field_ids": [f.pk for f in three]},
            content_type=JSON,
        )
        assert response.status_code == 403

    @pytest.mark.parametrize("ids", [[1], [], None])
    def test_invalid_is_422(self, as_, company, three, ids):
        body = {"entity": "person", "field_ids": ids if ids is not None else [three[0].pk] * 2}
        response = as_("owner").put(self.url(company), body, content_type=JSON)
        assert response.status_code == 422

    def test_non_member_gets_404(self, stranger, company):
        response = stranger.put(
            self.url(company), {"entity": "person", "field_ids": [1]}, content_type=JSON
        )
        assert response.status_code == 404
