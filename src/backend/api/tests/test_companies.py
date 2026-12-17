import uuid

import pytest

from app.companies.models import Company, Membership, Role, default_deal_card, default_deal_sidebar

pytestmark = pytest.mark.django_db

URL = "/api/companies"


def detail_url(company_id) -> str:
    return f"{URL}/{company_id}"


@pytest.fixture
def owned_company(user, company, make_membership) -> Company:
    make_membership(user, company, Role.OWNER)
    return company


@pytest.fixture
def stranger_client(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def client_with_role(make_user, make_api_client, company, make_membership):
    def _client(role: Role):
        member = make_user(f"{role}@example.com")
        make_membership(member, company, role)
        return make_api_client(member)

    return _client


class TestAuthentication:
    @pytest.mark.parametrize(
        ("method", "url"),
        [
            ("get", URL),
            ("post", URL),
            ("get", detail_url(uuid.uuid4())),
            ("patch", detail_url(uuid.uuid4())),
            ("delete", detail_url(uuid.uuid4())),
        ],
    )
    def test_requires_token(self, client, method, url):
        response = getattr(client, method)(url, content_type="application/json")
        assert response.status_code == 401


class TestList:
    def test_lists_only_my_companies_with_my_role(
        self, api_client, user, make_user, make_membership
    ):
        acme = Company.objects.create(name="Acme")
        globex = Company.objects.create(name="Globex")
        make_membership(user, globex, Role.MEMBER)
        make_membership(user, acme, Role.OWNER)
        make_membership(make_user("other@example.com"), Company.objects.create(name="Hidden"))

        response = api_client.get(URL)

        assert response.status_code == 200
        body = response.json()["results"]
        assert [(c["name"], c["role"]) for c in body] == [
            ("Acme", "owner"),
            ("Globex", "member"),
        ]
        assert set(body[0]) == {
            "id",
            "name",
            "role",
            "deal_card",
            "deal_sidebar",
            "created_at",
            "updated_at",
        }
        assert body[0]["deal_card"] == default_deal_card()
        assert body[0]["deal_sidebar"] == default_deal_sidebar()

    def test_excludes_inactive_companies(self, api_client, user, make_membership):
        make_membership(user, Company.objects.create(name="Old", is_active=False))
        response = api_client.get(URL)
        assert response.json()["count"] == 0
        assert response.json()["results"] == []


class TestCreate:
    def test_creates_company_and_makes_me_owner(self, api_client, user):
        response = api_client.post(URL, {"name": "  Acme  "}, content_type="application/json")

        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Acme"
        assert body["role"] == "owner"
        membership = Membership.objects.get(company_id=body["id"])
        assert membership.user == user
        assert membership.role == Role.OWNER

    def test_new_company_comes_with_the_default_pipeline(self, api_client):
        company_id = api_client.post(URL, {"name": "Acme"}, content_type="application/json").json()[
            "id"
        ]
        response = api_client.get(f"{detail_url(company_id)}/pipelines")
        assert response.status_code == 200
        [pipeline] = response.json()["results"]
        assert pipeline["name"] == "Vendas"
        assert [s["name"] for s in pipeline["stages"]] == [
            "Qualificado",
            "Contato feito",
            "Demo agendada",
            "Proposta feita",
            "Negociação iniciada",
        ]

    @pytest.mark.parametrize("payload", [{}, {"name": ""}, {"name": "   "}, {"name": "a" * 151}])
    def test_rejects_invalid_name(self, api_client, payload):
        response = api_client.post(URL, payload, content_type="application/json")
        assert response.status_code == 422
        assert not Company.objects.exists()


class TestRetrieve:
    def test_member_can_retrieve(self, api_client, owned_company):
        response = api_client.get(detail_url(owned_company.pk))
        assert response.status_code == 200
        assert response.json()["id"] == str(owned_company.pk)
        assert response.json()["deal_card"] == default_deal_card()
        assert response.json()["deal_sidebar"] == default_deal_sidebar()

    def test_non_member_gets_404(self, stranger_client, owned_company):
        response = stranger_client.get(detail_url(owned_company.pk))
        assert response.status_code == 404

    def test_unknown_id_gets_404(self, api_client):
        assert api_client.get(detail_url(uuid.uuid4())).status_code == 404

    def test_invalid_uuid_gets_422(self, api_client):
        assert api_client.get(detail_url("123")).status_code == 422

    def test_inactive_company_gets_404(self, api_client, owned_company):
        owned_company.is_active = False
        owned_company.save()
        assert api_client.get(detail_url(owned_company.pk)).status_code == 404


class TestUpdate:
    @pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
    def test_managers_can_update(self, client_with_role, company, role):
        response = client_with_role(role).patch(
            detail_url(company.pk), {"name": "Acme Corp"}, content_type="application/json"
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Acme Corp"
        company.refresh_from_db()
        assert company.name == "Acme Corp"

    def test_member_cannot_update(self, client_with_role, company):
        response = client_with_role(Role.MEMBER).patch(
            detail_url(company.pk), {"name": "Hacked"}, content_type="application/json"
        )
        assert response.status_code == 403
        company.refresh_from_db()
        assert company.name == "Acme"

    def test_non_member_gets_404(self, stranger_client, owned_company):
        response = stranger_client.patch(
            detail_url(owned_company.pk), {"name": "Hacked"}, content_type="application/json"
        )
        assert response.status_code == 404

    def test_empty_payload_changes_nothing(self, api_client, owned_company):
        response = api_client.patch(
            detail_url(owned_company.pk), {}, content_type="application/json"
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Acme"

    def test_rejects_blank_name(self, api_client, owned_company):
        response = api_client.patch(
            detail_url(owned_company.pk), {"name": " "}, content_type="application/json"
        )
        assert response.status_code == 422


LAYOUT = {"card": ["value", "tags"], "tooltip": ["created_at", "tags", "updated_at"]}


class TestUpdateDealCard:
    def patch(self, client, company, payload):
        return client.patch(detail_url(company.pk), payload, content_type="application/json")

    @pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
    def test_managers_save_the_layout_keeping_order(self, client_with_role, company, role):
        response = self.patch(client_with_role(role), company, {"deal_card": LAYOUT})
        assert response.status_code == 200
        assert response.json()["deal_card"] == LAYOUT
        company.refresh_from_db()
        assert company.deal_card == LAYOUT

    def test_empty_lists_are_allowed(self, client_with_role, company):
        layout = {"card": [], "tooltip": []}
        response = self.patch(client_with_role(Role.OWNER), company, {"deal_card": layout})
        assert response.status_code == 200
        assert response.json()["deal_card"] == layout

    def test_member_gets_403(self, client_with_role, company):
        response = self.patch(client_with_role(Role.MEMBER), company, {"deal_card": LAYOUT})
        assert response.status_code == 403
        company.refresh_from_db()
        assert company.deal_card == default_deal_card()

    def test_non_member_gets_404(self, stranger_client, owned_company):
        response = self.patch(stranger_client, owned_company, {"deal_card": LAYOUT})
        assert response.status_code == 404

    @pytest.mark.parametrize(
        "layout",
        [
            {"card": ["nope"], "tooltip": []},
            {"card": ["stage_time"], "tooltip": []},
            {"card": [], "tooltip": ["title"]},
            {"card": ["tags", "tags"], "tooltip": []},
            {"card": [], "tooltip": ["value", "value"]},
            {"card": []},
        ],
    )
    def test_invalid_layout_gets_422(self, api_client, owned_company, layout):
        assert self.patch(api_client, owned_company, {"deal_card": layout}).status_code == 422

    def test_patching_only_the_name_keeps_the_layout(self, api_client, owned_company):
        self.patch(api_client, owned_company, {"deal_card": LAYOUT})
        response = self.patch(api_client, owned_company, {"name": "Renamed"})
        assert response.json()["deal_card"] == LAYOUT


SIDEBAR = {
    "sections": ["deal", "group:12", "person"],
    "fields": {"deal": {"order": ["value", "origem_wv_3"], "hidden": ["tags"]}, "person": {}},
}
SIDEBAR_OUT = {**SIDEBAR, "fields": {**SIDEBAR["fields"], "person": {"order": [], "hidden": []}}}


class TestUpdateDealSidebar:
    def patch(self, client, company, payload):
        return client.patch(detail_url(company.pk), payload, content_type="application/json")

    @pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
    def test_managers_save_the_layout_keeping_order(self, client_with_role, company, role):
        client = client_with_role(role)
        response = self.patch(client, company, {"deal_sidebar": SIDEBAR})
        assert response.status_code == 200
        assert response.json()["deal_sidebar"] == SIDEBAR_OUT
        assert client.get(detail_url(company.pk)).json()["deal_sidebar"] == SIDEBAR_OUT
        company.refresh_from_db()
        assert company.deal_sidebar == SIDEBAR

    def test_member_gets_403(self, client_with_role, company):
        response = self.patch(client_with_role(Role.MEMBER), company, {"deal_sidebar": SIDEBAR})
        assert response.status_code == 403
        company.refresh_from_db()
        assert company.deal_sidebar == default_deal_sidebar()

    def test_non_member_gets_404(self, stranger_client, owned_company):
        response = self.patch(stranger_client, owned_company, {"deal_sidebar": SIDEBAR})
        assert response.status_code == 404

    @pytest.mark.parametrize(
        "layout",
        [
            {"sections": ["Bad Key"]},
            {"sections": ["x" * 101]},
            {"sections": [""]},
            {"sections": ["a", "a"]},
            {"sections": [f"s{i}" for i in range(101)]},
            {"fields": {"BAD": {}}},
            {"fields": {f"s{i}": {} for i in range(101)}},
            {"fields": {"a": {"order": ["x", "x"]}}},
            {"fields": {"a": {"hidden": ["x", "x"]}}},
            {"fields": {"a": {"order": [f"f{i}" for i in range(201)]}}},
            {"fields": {"a": {"hidden": ["no-dash"]}}},
        ],
    )
    def test_invalid_layout_gets_422(self, api_client, owned_company, layout):
        assert self.patch(api_client, owned_company, {"deal_sidebar": layout}).status_code == 422


class TestDelete:
    def test_owner_soft_deletes(self, api_client, owned_company):
        response = api_client.delete(detail_url(owned_company.pk))

        assert response.status_code == 204
        owned_company.refresh_from_db()
        assert owned_company.is_active is False
        assert api_client.get(detail_url(owned_company.pk)).status_code == 404

    @pytest.mark.parametrize("role", [Role.ADMIN, Role.MEMBER])
    def test_non_owner_cannot_delete(self, client_with_role, company, role):
        response = client_with_role(role).delete(detail_url(company.pk))
        assert response.status_code == 403
        company.refresh_from_db()
        assert company.is_active is True

    def test_non_member_gets_404(self, stranger_client, owned_company):
        assert stranger_client.delete(detail_url(owned_company.pk)).status_code == 404


class TestListSearchAndOrdering:
    @pytest.fixture
    def three(self, user, make_membership):
        names = ["Beta Ltda", "alpha corp", "Gamma SA"]
        companies = [Company.objects.create(name=n) for n in names]
        for c in companies:
            make_membership(user, c, Role.MEMBER)
        return companies

    def names(self, response):
        assert response.status_code == 200
        return [c["name"] for c in response.json()["results"]]

    def test_default_ordering_is_name(self, api_client, three):
        assert self.names(api_client.get(URL)) == ["alpha corp", "Beta Ltda", "Gamma SA"]

    def test_descending_by_name(self, api_client, three):
        names = self.names(api_client.get(URL, {"ordering": "-name"}))
        assert names == ["Gamma SA", "Beta Ltda", "alpha corp"]

    def test_by_created_at(self, api_client, three):
        names = self.names(api_client.get(URL, {"ordering": "-created_at"}))
        assert names == ["Gamma SA", "alpha corp", "Beta Ltda"]

    def test_search_is_case_insensitive(self, api_client, three):
        assert self.names(api_client.get(URL, {"search": "ALPHA"})) == ["alpha corp"]

    def test_search_terms_are_anded(self, api_client, three):
        assert self.names(api_client.get(URL, {"search": "beta ltda"})) == ["Beta Ltda"]
        assert self.names(api_client.get(URL, {"search": "beta gamma"})) == []

    def test_search_never_reaches_other_tenants(self, api_client, three):
        Company.objects.create(name="alpha hidden")
        assert self.names(api_client.get(URL, {"search": "alpha"})) == ["alpha corp"]

    def test_pages_are_stable_when_values_tie(self, api_client, user, make_membership):
        for _ in range(7):
            make_membership(user, Company.objects.create(name="Same"), Role.MEMBER)
        seen = []
        for page in (1, 2, 3, 4):
            body = api_client.get(URL, {"page_size": 2, "page": page}).json()
            seen += [c["id"] for c in body["results"]]
        assert len(seen) == 7
        assert len(set(seen)) == 7


class TestCreateLimit:
    def test_second_owned_company_gets_409(self, api_client, user, make_membership, company):
        make_membership(user, company, Role.OWNER)
        response = api_client.post(URL, {"name": "Second"}, content_type="application/json")
        assert response.status_code == 409
        assert response.json() == {"detail": "You already own a company."}
