import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from app.companies.models import Company, Role
from app.corporations import services as corp_services
from app.deals import services
from app.deals.models import Deal
from app.people import services as people_services
from app.pipelines import services as pipeline_services
from app.tags import services as tag_services
from app.tags.models import TagEntity

pytestmark = pytest.mark.django_db

JSON = "application/json"
ALL_ROLES = ["owner", "admin", "member"]
COUNTS = [
    "activities_count",
    "done_activities_count",
    "pending_activities_count",
    "email_messages_count",
]
SHAPE = {
    "id",
    "name",
    "value",
    "currency",
    "status",
    "lost_reason",
    "lost_reason_detail",
    "lost_note",
    "pipeline_id",
    "stage_id",
    "person_id",
    "person_name",
    "corporation_id",
    "corporation_name",
    "owner_id",
    "owner_name",
    "tags",
    "custom_fields",
    "won_at",
    "lost_at",
    "closed_at",
    "stage_changed_at",
    "created_at",
    "updated_at",
    "next_activity_at",
    "next_activity_date",
    "next_activity_time",
    "last_activity_at",
    "last_email_received_at",
    "last_email_sent_at",
    "last_activity_updated_at",
    "last_activity_deleted_at",
    "last_activity_updated_by_id",
    "last_activity_deleted_by_id",
    *COUNTS,
}


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/deals"


def detail_url(company, deal) -> str:
    return f"{list_url(company)}/{deal.pk}"


def make_pipeline(actor, name="Sales"):
    pipeline = pipeline_services.create_pipeline(actor=actor, name=name, stages=["New", "Won it"])
    return pipeline, list(pipeline.stages.all())


def deal_tag(actor, name="Hot"):
    return tag_services.create_tag(actor=actor, name=name, entity=TagEntity.DEAL)


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def pipe(team):
    return make_pipeline(team["owner"])


@pytest.fixture
def person(team):
    return people_services.create_person(actor=team["owner"], name="Ann")


@pytest.fixture
def corporation(team):
    return corp_services.create_corporation(actor=team["owner"], name="Acme SA")


@pytest.fixture
def deal(team, pipe, person):
    pipeline, stages = pipe
    return services.create_deal(
        actor=team["owner"],
        name="Big deal",
        pipeline_id=pipeline.pk,
        stage_id=stages[0].pk,
        person_id=person.pk,
    )


@pytest.fixture
def payload(pipe, person):
    pipeline, stages = pipe
    return {
        "name": "New deal",
        "pipeline_id": pipeline.pk,
        "stage_id": stages[0].pk,
        "person_id": person.pk,
    }


@pytest.fixture
def other_tenant(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    pipeline, stages = make_pipeline(owner, "Theirs")
    other_person = people_services.create_person(actor=owner, name="Eve")
    other_deal = services.create_deal(
        actor=owner,
        name="Secret",
        pipeline_id=pipeline.pk,
        stage_id=stages[0].pk,
        person_id=other_person.pk,
    )
    return {"pipeline": pipeline, "stages": stages, "person": other_person, "deal": other_deal}


def names(client, company, query=None):
    return [d["name"] for d in client.get(list_url(company), query or {}).json()["results"]]


def patch(client, company, deal, body):
    return client.patch(detail_url(company, deal), body, content_type=JSON)


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_list_and_create_need_a_token(self, client, company, method):
        assert getattr(client, method)(list_url(company)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, deal, method):
        assert getattr(client, method)(detail_url(company, deal)).status_code == 401


class TestTenancy:
    def test_non_member_gets_404(self, stranger, company, deal, payload):
        assert stranger.get(list_url(company)).status_code == 404
        assert stranger.post(list_url(company), payload, content_type=JSON).status_code == 404
        assert stranger.get(detail_url(company, deal)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, other_tenant):
        assert as_("owner").get(list_url(company)).json()["count"] == 0

    def test_foreign_deal_through_own_company_is_404(self, as_, company, other_tenant):
        client = as_("owner")
        url = detail_url(company, other_tenant["deal"])
        assert client.get(url).status_code == 404
        assert client.patch(url, {"name": "x"}, content_type=JSON).status_code == 404
        assert client.delete(url).status_code == 404
        assert Deal.objects.filter(pk=other_tenant["deal"].pk).exists()

    @pytest.mark.parametrize("key", ["person_id", "pipeline_id", "stage_id"])
    def test_foreign_references_are_422(self, as_, company, payload, other_tenant, key):
        foreign = {
            "person_id": other_tenant["person"].pk,
            "pipeline_id": other_tenant["pipeline"].pk,
            "stage_id": other_tenant["stages"][0].pk,
        }
        body = {**payload, key: foreign[key]}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 422


class TestShape:
    def test_response_shape(self, as_, team, company, payload, corporation):
        tag = deal_tag(team["owner"])
        body = {
            **payload,
            "value": "1234.50",
            "corporation_id": corporation.pk,
            "tag_ids": [tag.pk],
        }
        response = as_("owner").post(list_url(company), body, content_type=JSON)
        assert response.status_code == 201
        out = response.json()
        assert set(out) == SHAPE
        assert out["value"] == "1234.50"  # Decimal is serialized as a JSON string
        assert out["currency"] == "BRL"
        assert out["status"] == "open"
        assert out["lost_reason"] == ""
        assert out["person_id"] == payload["person_id"]
        assert out["corporation_id"] == corporation.pk
        assert out["owner_id"] == team["owner"].user_id
        assert out["person_name"] == "Ann"
        assert out["corporation_name"] == "Acme SA"
        assert out["owner_name"] == team["owner"].user.email  # no name: falls back to e-mail
        assert out["tags"] == [{"id": tag.pk, "name": "Hot", "color": tag.color}]
        assert out["stage_changed_at"] is not None
        assert out["won_at"] is out["lost_at"] is out["closed_at"] is None
        assert all(out[f] == 0 for f in COUNTS)
        assert (
            out["next_activity_at"]
            is out["next_activity_date"]
            is out["next_activity_time"]
            is None
        )
        assert out["last_activity_deleted_by_id"] is None

    def test_value_defaults_to_zero(self, as_, company, payload):
        out = as_("owner").post(list_url(company), payload, content_type=JSON).json()
        assert float(out["value"]) == 0


class TestList:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_read(self, as_, company, deal, role):
        body = as_(role).get(list_url(company)).json()
        assert body["count"] == 1
        assert set(body["results"][0]) == SHAPE

    def test_search(self, as_, team, company, pipe, deal, corporation):
        pipeline, stages = pipe
        services.create_deal(
            actor=team["owner"],
            name="Other",
            pipeline_id=pipeline.pk,
            stage_id=stages[0].pk,
            corporation_id=corporation.pk,
        )
        client = as_("owner")
        assert names(client, company, {"search": "big"}) == ["Big deal"]
        assert names(client, company, {"search": "ann"}) == ["Big deal"]
        assert names(client, company, {"search": "acme"}) == ["Other"]

    def test_ordering(self, as_, team, company, pipe, deal, person):
        pipeline, stages = pipe
        for name, value in [("alpha", Decimal("5")), ("Zeta", Decimal("1"))]:
            services.create_deal(
                actor=team["owner"],
                name=name,
                value=value,
                pipeline_id=pipeline.pk,
                stage_id=stages[0].pk,
                person_id=person.pk,
            )
        client = as_("owner")
        assert names(client, company) == ["Zeta", "alpha", "Big deal"]  # -created_at
        assert names(client, company, {"ordering": "name"}) == ["alpha", "Big deal", "Zeta"]
        assert names(client, company, {"ordering": "-value"}) == ["alpha", "Zeta", "Big deal"]
        assert names(client, company, {"ordering": "value"}) == ["Big deal", "Zeta", "alpha"]
        # Next activity: soonest first, deals without one last (either direction).
        now = timezone.now()
        Deal.objects.filter(name="Zeta").update(next_activity_at=now + timedelta(days=2))
        Deal.objects.filter(name="alpha").update(next_activity_at=now - timedelta(days=1))
        soonest = names(client, company, {"ordering": "next_activity_at"})
        assert soonest == ["alpha", "Zeta", "Big deal"]
        latest = names(client, company, {"ordering": "-next_activity_at"})
        assert latest == ["Zeta", "alpha", "Big deal"]

    def test_filters(self, as_, team, company, pipe, deal, person, corporation):
        _, stages = pipe
        other_pipe, other_stages = make_pipeline(team["owner"], "Second")
        tag = deal_tag(team["owner"])
        won = services.create_deal(
            actor=team["owner"],
            name="Tagged",
            value=Decimal("100"),
            pipeline_id=other_pipe.pk,
            stage_id=other_stages[1].pk,
            corporation_id=corporation.pk,
            owner_id=team["member"].user_id,
            tag_ids=[tag.pk],
        )
        services.update_deal(actor=team["owner"], deal_id=won.pk, status="won")
        client = as_("owner")
        assert names(client, company, {"status": "won"}) == ["Tagged"]
        assert names(client, company, {"status": "open"}) == ["Big deal"]
        assert names(client, company, {"pipeline_id": other_pipe.pk}) == ["Tagged"]
        assert names(client, company, {"stage_id": stages[0].pk}) == ["Big deal"]
        assert names(client, company, {"person_id": person.pk}) == ["Big deal"]
        assert names(client, company, {"corporation_id": corporation.pk}) == ["Tagged"]
        assert names(client, company, {"owner_id": team["member"].user_id}) == ["Tagged"]
        assert names(client, company, {"tag_id": tag.pk}) == ["Tagged"]
        assert names(client, company, {"value_min": "50"}) == ["Tagged"]
        assert names(client, company, {"value_max": "50"}) == ["Big deal"]
        assert names(client, company, {"value_min": "0", "value_max": "100"}) == [
            "Tagged",
            "Big deal",
        ]
        assert names(client, company, {"created_after": "2999-01-01T00:00:00Z"}) == []
        assert len(names(client, company, {"created_before": "2999-01-01T00:00:00Z"})) == 2
        assert client.get(list_url(company), {"status": "bogus"}).status_code == 422


class TestCreate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_create(self, as_, company, payload, role):
        body = {**payload, "name": " Ana "}
        response = as_(role).post(list_url(company), body, content_type=JSON)
        assert response.status_code == 201
        assert response.json()["name"] == "Ana"

    @pytest.mark.parametrize(
        "extra",
        [
            {"name": "  "},
            {"name": "x" * 256},
            {"value": "-1"},
            {"value": "1.234"},
            {"value": "1" * 14},
            {"currency": "USD"},
            {"owner_id": 999999},
            {"tag_ids": [999999]},
            {"person_id": 999999},
            {"corporation_id": 999999},
        ],
    )
    def test_invalid_input(self, as_, company, payload, extra):
        body = {**payload, **extra}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 422

    @pytest.mark.parametrize("missing", ["name", "pipeline_id", "stage_id"])
    def test_missing_required(self, as_, company, payload, missing):
        del payload[missing]
        assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422

    def test_no_person_nor_corporation(self, as_, company, payload):
        del payload["person_id"]
        response = as_("owner").post(list_url(company), payload, content_type=JSON)
        assert response.status_code == 422

    def test_stage_of_another_pipeline(self, as_, team, company, payload):
        _, other_stages = make_pipeline(team["owner"], "Second")
        body = {**payload, "stage_id": other_stages[0].pk}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 422

    def test_person_tag_is_rejected(self, as_, team, company, payload):
        person_tag = tag_services.create_tag(actor=team["owner"], name="P")
        body = {**payload, "tag_ids": [person_tag.pk]}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 422


class TestDetailUpdateDelete:
    def test_detail(self, as_, company, deal):
        response = as_("member").get(detail_url(company, deal))
        assert response.status_code == 200
        assert response.json()["id"] == deal.pk

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, as_, company, deal, role):
        response = patch(as_(role), company, deal, {"name": "Renamed", "value": "10.5"})
        assert response.status_code == 200
        assert response.json()["name"] == "Renamed"
        assert float(response.json()["value"]) == 10.5

    def test_owner_null_clears_owner(self, as_, company, deal):
        assert deal.owner_id is not None
        response = patch(as_("owner"), company, deal, {"owner_id": None})
        assert response.status_code == 200
        assert response.json()["owner_id"] is None

    def test_replace_tags(self, as_, team, company, deal):
        tag = deal_tag(team["owner"])
        client = as_("owner")
        out = patch(client, company, deal, {"tag_ids": [tag.pk]}).json()
        assert [t["id"] for t in out["tags"]] == [tag.pk]
        assert patch(client, company, deal, {"tag_ids": []}).json()["tags"] == []

    def test_link_corporation_and_unlink_person(self, as_, company, deal, corporation):
        client = as_("owner")
        out = patch(client, company, deal, {"corporation_id": corporation.pk}).json()
        assert out["corporation_id"] == corporation.pk
        out = patch(client, company, deal, {"person_id": None}).json()
        assert (out["person_id"], out["corporation_id"]) == (None, corporation.pk)

    @pytest.mark.parametrize(
        "body",
        [
            {"name": None},
            {"value": None},
            {"currency": None},
            {"pipeline_id": None},
            {"stage_id": None},
            {"tag_ids": None},
            {"status": None},
            {"lost_reason": None},
            {"lost_note": None},
            {"lost_note": "too early"},  # deal is open
            {"name": ""},
            {"value": "-1"},
            {"value": "1.234"},
            {"status": "bogus"},
            {"lost_reason": "x" * 256},
            {"lost_reason": "too early"},  # deal is open
            {"lost_reason_detail": None},
            {"lost_reason_detail": "x" * 256},
            {"status": "lost", "lost_reason": "Outro"},  # the detail is missing
            {"person_id": None},  # the last link
            {"person_id": 999999},
            {"stage_id": 999999},
            {"tag_ids": [999999]},
        ],
    )
    def test_update_invalid(self, as_, company, deal, body):
        assert patch(as_("owner"), company, deal, body).status_code == 422

    def test_update_with_other_tenant_references(self, as_, company, deal, other_tenant):
        client = as_("owner")
        body = {"person_id": other_tenant["person"].pk}
        assert patch(client, company, deal, body).status_code == 422
        body = {
            "pipeline_id": other_tenant["pipeline"].pk,
            "stage_id": other_tenant["stages"][0].pk,
        }
        assert patch(client, company, deal, body).status_code == 422

    def test_stage_of_another_pipeline(self, as_, team, company, deal):
        _, other_stages = make_pipeline(team["owner"], "Second")
        response = patch(as_("owner"), company, deal, {"stage_id": other_stages[0].pk})
        assert response.status_code == 422

    def test_stage_change_updates_stage_changed_at(self, as_, company, deal, pipe):
        _, stages = pipe
        client = as_("owner")
        before = client.get(detail_url(company, deal)).json()["stage_changed_at"]
        out = patch(client, company, deal, {"stage_id": stages[1].pk}).json()
        assert out["stage_id"] == stages[1].pk
        assert out["stage_changed_at"] > before
        same = patch(client, company, deal, {"stage_id": stages[1].pk}).json()
        assert same["stage_changed_at"] == out["stage_changed_at"]

    def test_status_flow(self, as_, company, deal):
        client = as_("owner")
        won = patch(client, company, deal, {"status": "won"}).json()
        assert won["status"] == "won"
        assert won["won_at"]
        assert won["closed_at"]
        assert won["lost_at"] is None
        body = {"status": "lost", "lost_reason": " Too pricey ", "lost_note": " Went with X "}
        lost = patch(client, company, deal, body).json()
        assert lost["status"] == "lost"
        assert lost["lost_reason"] == "Too pricey"
        assert lost["lost_note"] == "Went with X"
        assert lost["lost_at"]
        assert lost["closed_at"]
        assert lost["won_at"] is None
        reopened = patch(client, company, deal, {"status": "open"}).json()
        assert reopened["status"] == "open"
        assert reopened["lost_reason"] == reopened["lost_note"] == ""
        assert reopened["won_at"] is reopened["lost_at"] is reopened["closed_at"] is None
        other = {"status": "lost", "lost_reason": "Outro", "lost_reason_detail": "NÃO quis comprar"}
        out = patch(client, company, deal, other).json()
        assert out["lost_reason_detail"] == "Não quis comprar"

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, as_, company, deal, role):
        client = as_(role)
        assert client.delete(detail_url(company, deal)).status_code == 204
        assert client.get(detail_url(company, deal)).status_code == 404
        assert client.get(list_url(company)).json()["count"] == 0


class TestCardNames:
    def test_owner_name_and_missing_links(self, as_, team, company, payload, corporation):
        team["admin"].user.name = "Bia Souza"
        team["admin"].user.save()
        body = {**payload, "person_id": None, "corporation_id": corporation.pk}
        body["owner_id"] = team["admin"].user_id
        out = as_("owner").post(list_url(company), body, content_type=JSON).json()
        assert out["owner_name"] == "Bia Souza"
        assert out["person_name"] is None
        assert out["corporation_name"] == "Acme SA"

    def test_no_owner(self, as_, company, deal):
        out = patch(as_("owner"), company, deal, {"owner_id": None})
        assert out.json()["owner_name"] is None


def summary_url(company) -> str:
    return f"{list_url(company)}/summary"


class TestSummary:
    def test_needs_a_token(self, client, company):
        assert client.get(summary_url(company)).status_code == 401

    def test_non_member_gets_404(self, stranger, company):
        assert stranger.get(summary_url(company)).status_code == 404

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_counts_and_totals_per_stage(self, as_, team, company, pipe, deal, role, other_tenant):
        pipeline, stages = pipe
        tag = deal_tag(team["owner"])
        for value in ("100.50", "200"):
            services.create_deal(
                actor=team["owner"],
                name="More",
                value=Decimal(value),
                pipeline_id=pipeline.pk,
                stage_id=stages[1].pk,
                person_id=deal.person_id,
                tag_ids=[tag.pk],
            )
        response = as_(role).get(summary_url(company), {"pipeline_id": pipeline.pk})
        assert response.status_code == 200
        assert response.json() == [
            {"stage_id": stages[0].pk, "count": 1, "total_value": "0.00"},
            {"stage_id": stages[1].pk, "count": 2, "total_value": "300.50"},
        ]

    def test_uses_the_deal_filters(self, as_, team, company, pipe, deal):
        _, stages = pipe
        tag = deal_tag(team["owner"])
        other = deal_tag(team["owner"], "Cold")
        services.update_deal(actor=team["owner"], deal_id=deal.pk, tag_ids=[tag.pk, other.pk])
        client = as_("owner")
        # Two tags on one deal must not count it twice.
        assert client.get(summary_url(company), {"tag_id": tag.pk}).json() == [
            {"stage_id": stages[0].pk, "count": 1, "total_value": "0.00"}
        ]
        assert client.get(summary_url(company), {"status": "won"}).json() == []
        assert client.get(summary_url(company), {"status": "bogus"}).status_code == 422


class TestStageHistory:
    def url(self, company, deal):
        return f"{detail_url(company, deal)}/stage-history"

    def test_needs_a_token(self, client, company, deal):
        assert client.get(self.url(company, deal)).status_code == 401

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_lists_each_stage_entered(self, as_, team, company, deal, pipe, role):
        _, (new, won) = pipe
        patch(as_("owner"), company, deal, {"stage_id": won.pk})

        response = as_(role).get(self.url(company, deal))

        assert response.status_code == 200
        body = response.json()
        assert [e["stage_id"] for e in body] == [new.pk, won.pk]
        assert set(body[0]) == {"stage_id", "entered_at"}

    def test_other_tenant_and_stranger_get_404(self, as_, stranger, company, other_tenant, deal):
        assert as_("owner").get(self.url(company, other_tenant["deal"])).status_code == 404
        assert stranger.get(self.url(company, deal)).status_code == 404


def test_changing_the_owner_moves_the_person_too(as_, team, company, deal, person):
    response = patch(as_("admin"), company, deal, {"owner_id": team["member"].user_id})

    assert response.status_code == 200
    assert person.__class__.all_objects.get(pk=person.pk).owner_id == team["member"].user_id


class TestConditions:
    @staticmethod
    def query(*conds, mode="all") -> dict:
        return {"conditions": json.dumps({mode: list(conds)})}

    @pytest.fixture
    def person_cond(self):
        return {"entity": "person", "field": "name", "operator": "is", "value": "ann"}

    def test_needs_a_token(self, client, company, person_cond):
        assert client.get(list_url(company), self.query(person_cond)).status_code == 401
        assert client.get(summary_url(company), self.query(person_cond)).status_code == 401

    def test_non_member_gets_404(self, stranger, company, person_cond):
        assert stranger.get(list_url(company), self.query(person_cond)).status_code == 404
        assert stranger.get(summary_url(company), self.query(person_cond)).status_code == 404

    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_filters_the_list(self, as_, team, company, pipe, deal, person_cond, role):
        pipeline, stages = pipe
        services.create_deal(
            actor=team["owner"],
            name="Other",
            pipeline_id=pipeline.pk,
            stage_id=stages[0].pk,
            person_id=people_services.create_person(actor=team["owner"], name="Zed").pk,
        )
        client = as_(role)
        assert names(client, company, self.query(person_cond)) == ["Big deal"]
        assert names(client, company, self.query(person_cond, mode="any")) == ["Big deal"]
        assert names(client, company) == ["Other", "Big deal"]
        assert names(client, company, {"conditions": '{"all": [], "any": []}'}) == [
            "Other",
            "Big deal",
        ]

    def test_filters_the_summary(self, as_, company, pipe, deal, person_cond):
        _, stages = pipe
        client = as_("member")
        assert client.get(summary_url(company), self.query(person_cond)).json() == [
            {"stage_id": stages[0].pk, "count": 1, "total_value": "0.00"}
        ]
        miss = {**person_cond, "value": "nobody"}
        assert client.get(summary_url(company), self.query(miss)).json() == []

    @pytest.mark.parametrize(
        "raw",
        [
            "not json",
            '{"all": "x"}',
            '{"all": [{"entity": "company", "field": "a", "operator": "is"}]}',
            '{"all": [{"entity": "deal", "field": "name"}]}',
            json.dumps({"all": [{"entity": "deal", "field": "name", "operator": "is"}] * 21}),
        ],
    )
    def test_malformed_conditions_are_422(self, as_, company, raw):
        for url in (list_url(company), summary_url(company)):
            assert as_("owner").get(url, {"conditions": raw}).status_code == 422

    def test_unknown_field_or_operator_is_422(self, as_, company):
        bad_field = {"entity": "deal", "field": "foo", "operator": "is", "value": 1}
        bad_op = {"entity": "deal", "field": "name", "operator": "gt", "value": 1}
        for cond, text in ((bad_field, "Unknown field 'deal.foo'."), (bad_op, "doesn't apply")):
            for url in (list_url(company), summary_url(company)):
                response = as_("owner").get(url, self.query(cond))
                assert response.status_code == 422
                assert text in response.json()["detail"]

    def test_other_tenants_deals_stay_hidden(self, as_, company, other_tenant, deal):
        cond = {"entity": "person", "field": "name", "operator": "is", "value": "eve"}
        assert names(as_("owner"), company, self.query(cond)) == []
        url = list_url(other_tenant["deal"].company)
        assert as_("owner").get(url, self.query(cond)).status_code == 404
