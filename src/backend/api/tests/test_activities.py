from datetime import date, time

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from app.activities import services
from app.activities.models import Activity
from app.companies.models import Company, Role
from app.corporations import services as corp_services
from app.deals import services as deal_services
from app.people import services as people_services
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db

JSON = "application/json"
SHAPE = {
    "id",
    "type",
    "subject",
    "due_date",
    "due_time",
    "duration",
    "deal_id",
    "deal_name",
    "person_id",
    "person_name",
    "corporation_id",
    "corporation_name",
    "participants",
    "note",
    "priority",
    "location",
    "reminder_minutes",
    "remind_at",
    "done",
    "done_at",
    "pinned_at",
    "owner_id",
    "owner_name",
    "created_at",
    "updated_at",
}


def list_url(company) -> str:
    return f"/api/companies/{company.pk}/activities"


def detail_url(company, activity) -> str:
    return f"{list_url(company)}/{activity.pk}"


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def make_deal(team):
    pipeline = pipeline_services.create_pipeline(actor=team["owner"], name="Sales", stages=["New"])
    person = people_services.create_person(actor=team["owner"], name="Ann")

    def make(name="Big deal", **links):
        links = links or {"person_id": person.pk}
        return deal_services.create_deal(
            actor=team["owner"],
            name=name,
            pipeline_id=pipeline.pk,
            stage_id=pipeline.stages.get().pk,
            **links,
        )

    return make


@pytest.fixture
def deal(make_deal):
    return make_deal()


@pytest.fixture
def call(team):
    return services.create_activity_type(actor=team["owner"], name="Call", icon="phone")


@pytest.fixture
def meeting(team):
    return services.create_activity_type(actor=team["owner"], name="Meeting", icon="users")


@pytest.fixture
def payload(deal, call):
    return {
        "deal_id": deal.pk,
        "type_id": call.pk,
        "subject": "Call Ann",
        "due_date": "2030-01-10",
    }


@pytest.fixture
def activity(team, deal, call):
    return services.create_activity(
        actor=team["owner"],
        deal_id=deal.pk,
        type_id=call.pk,
        subject="Call Ann",
        due_date=date(2030, 1, 10),
    )


@pytest.fixture
def other_tenant(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    pipeline = pipeline_services.create_pipeline(actor=owner, name="Theirs", stages=["New"])
    eve = people_services.create_person(actor=owner, name="Eve")
    deal = deal_services.create_deal(
        actor=owner,
        name="Secret",
        pipeline_id=pipeline.pk,
        stage_id=pipeline.stages.get().pk,
        person_id=eve.pk,
    )
    kind = services.create_activity_type(actor=owner, name="Theirs", icon="mail")
    act = services.create_activity(
        actor=owner, deal_id=deal.pk, type_id=kind.pk, subject="Secret", due_date=date(2030, 1, 1)
    )
    return {"deal": deal, "type": kind, "activity": act, "person": eve}


def subjects(client, company, query=None):
    return [a["subject"] for a in client.get(list_url(company), query or {}).json()["results"]]


def patch(client, company, activity, body):
    return client.patch(detail_url(company, activity), body, content_type=JSON)


class TestAuthAndTenancy:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_list_and_create_need_a_token(self, client, company, method):
        assert getattr(client, method)(list_url(company)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, activity, method):
        assert getattr(client, method)(detail_url(company, activity)).status_code == 401

    def test_non_member_gets_404(self, stranger, company, activity, payload):
        assert stranger.get(list_url(company)).status_code == 404
        assert stranger.post(list_url(company), payload, content_type=JSON).status_code == 404
        assert stranger.get(detail_url(company, activity)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, activity, other_tenant):
        assert as_("owner").get(list_url(company)).json()["count"] == 1

    def test_foreign_activity_through_own_company_is_404(self, as_, company, other_tenant):
        client = as_("owner")
        url = detail_url(company, other_tenant["activity"])
        assert client.get(url).status_code == 404
        assert client.patch(url, {"subject": "x"}, content_type=JSON).status_code == 404
        assert client.delete(url).status_code == 404
        assert Activity.objects.filter(pk=other_tenant["activity"].pk).exists()

    @pytest.mark.parametrize("key", ["deal_id", "type_id"])
    def test_foreign_references_are_404_or_422(self, as_, company, payload, other_tenant, key):
        body = {**payload, key: other_tenant[key.removesuffix("_id")].pk}
        status = as_("owner").post(list_url(company), body, content_type=JSON).status_code
        assert status == (404 if key == "deal_id" else 422)

    def test_foreign_participant_is_422(self, as_, company, payload, other_tenant):
        body = {**payload, "participant_ids": [other_tenant["person"].pk]}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 422


class TestCreateAndShape:
    @pytest.mark.parametrize("role", ["owner", "admin", "member"])
    def test_every_role_can_create(self, as_, company, payload, role):
        response = as_(role).post(list_url(company), payload, content_type=JSON)
        assert response.status_code == 201

    def test_response_shape(self, as_, team, company, payload, call):
        ann = people_services.create_person(actor=team["owner"], name="Bob")
        body = {
            **payload,
            "subject": " Call Ann ",
            "due_time": "14:30:00",
            "duration": 45,
            "note": "n",
            "priority": "high",
            "location": "Room 1",
            "participant_ids": [ann.pk],
            "reminder_minutes": 15,
        }
        out = as_("owner").post(list_url(company), body, content_type=JSON).json()
        assert set(out) == SHAPE
        assert out["type"] == {"id": call.pk, "name": "Call", "icon": "phone"}
        assert out["subject"] == "Call Ann"
        assert (out["due_date"], out["due_time"], out["duration"]) == ("2030-01-10", "14:30:00", 45)
        assert out["participants"] == [{"id": ann.pk, "name": "Bob"}]
        assert (out["priority"], out["location"], out["note"]) == ("high", "Room 1", "n")
        assert out["reminder_minutes"] == 15
        assert out["done"] is False
        assert out["done_at"] is None
        assert out["owner_id"] == team["owner"].user_id
        assert out["owner_name"] == team["owner"].user.email
        assert out["deal_name"] == "Big deal"
        assert out["person_name"] == "Ann"

    def test_copies_person_and_corporation_from_the_deal(
        self, as_, team, company, make_deal, call, payload
    ):
        corp = corp_services.create_corporation(actor=team["owner"], name="Acme SA")
        both = make_deal(
            person_id=people_services.create_person(actor=team["owner"], name="Z").pk,
            corporation_id=corp.pk,
        )
        out = (
            as_("owner")
            .post(list_url(company), {**payload, "deal_id": both.pk}, content_type=JSON)
            .json()
        )
        assert out["person_name"] == "Z"
        assert (out["corporation_id"], out["corporation_name"]) == (corp.pk, "Acme SA")
        only_corp = make_deal(corporation_id=corp.pk)
        out = (
            as_("owner")
            .post(list_url(company), {**payload, "deal_id": only_corp.pk}, content_type=JSON)
            .json()
        )
        assert out["person_id"] is out["person_name"] is None

    def test_explicit_owner(self, as_, team, company, payload):
        body = {**payload, "owner_id": team["member"].user_id}
        out = as_("owner").post(list_url(company), body, content_type=JSON).json()
        assert out["owner_id"] == team["member"].user_id

    @pytest.mark.parametrize(
        "extra",
        [
            {"subject": "  "},
            {"subject": "x" * 256},
            {"priority": "urgent"},
            {"reminder_minutes": 7},
            {"duration": 0},
            {"location": "x" * 256},
            {"due_date": "nope"},
            {"owner_id": 999999},
            {"type_id": 999999},
            {"participant_ids": [999999]},
        ],
    )
    def test_invalid_input(self, as_, company, payload, extra):
        body = {**payload, **extra}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 422

    @pytest.mark.parametrize("missing", ["deal_id", "type_id", "subject", "due_date"])
    def test_missing_required(self, as_, company, payload, missing):
        del payload[missing]
        assert as_("owner").post(list_url(company), payload, content_type=JSON).status_code == 422

    def test_unknown_deal_is_404(self, as_, company, payload):
        body = {**payload, "deal_id": 999999}
        assert as_("owner").post(list_url(company), body, content_type=JSON).status_code == 404


class TestDetail:
    @pytest.mark.parametrize("role", ["owner", "admin", "member"])
    def test_every_role_can_read(self, as_, company, activity, role):
        response = as_(role).get(detail_url(company, activity))
        assert response.status_code == 200
        assert set(response.json()) == SHAPE

    def test_unknown_is_404(self, as_, company, activity):
        activity.pk = 999999
        assert as_("owner").get(detail_url(company, activity)).status_code == 404


class TestPatch:
    def test_edit_fields_and_clear_nullables(self, as_, team, company, activity, meeting):
        client = as_("owner")
        body = {
            "type_id": meeting.pk,
            "subject": " New ",
            "due_date": "2031-02-03",
            "due_time": "09:00:00",
            "duration": 30,
            "owner_id": team["owner"].user_id,
            "reminder_minutes": 5,
            "priority": "low",
            "note": "x",
            "location": "y",
        }
        out = patch(client, company, activity, body).json()
        assert out["type"]["id"] == meeting.pk
        assert (out["subject"], out["due_date"], out["due_time"]) == (
            "New",
            "2031-02-03",
            "09:00:00",
        )
        assert (out["duration"], out["owner_id"], out["reminder_minutes"]) == (
            30,
            team["owner"].user_id,
            5,
        )
        cleared = {"due_time": None, "duration": None, "owner_id": None, "reminder_minutes": None}
        out = patch(client, company, activity, cleared).json()
        assert all(out[k] is None for k in cleared)
        assert out["owner_name"] is None

    def test_participants(self, as_, team, company, activity):
        bob = people_services.create_person(actor=team["owner"], name="Bob")
        out = patch(as_("owner"), company, activity, {"participant_ids": [bob.pk]}).json()
        assert [p["name"] for p in out["participants"]] == ["Bob"]
        assert (
            patch(as_("owner"), company, activity, {"participant_ids": []}).json()["participants"]
            == []
        )

    def test_complete_and_reopen(self, as_, company, activity):
        client = as_("owner")
        out = patch(client, company, activity, {"done": True}).json()
        assert out["done"] is True
        assert out["done_at"] is not None
        out = patch(client, company, activity, {"done": False}).json()
        assert out["done"] is False
        assert out["done_at"] is None

    def test_pin_and_unpin(self, as_, company, activity):
        client = as_("member")
        out = patch(client, company, activity, {"pinned": True}).json()
        assert out["pinned_at"] is not None
        assert patch(client, company, activity, {"pinned": False}).json()["pinned_at"] is None

    def test_pin_foreign_activity_is_404(self, as_, company, other_tenant):
        response = patch(as_("owner"), company, other_tenant["activity"], {"pinned": True})
        assert response.status_code == 404

    @pytest.mark.parametrize(
        "field",
        [
            "type_id",
            "subject",
            "due_date",
            "note",
            "priority",
            "location",
            "participant_ids",
            "done",
            "pinned",
        ],
    )
    def test_null_rejected_on_non_nullable(self, as_, company, activity, field):
        assert patch(as_("owner"), company, activity, {field: None}).status_code == 422

    @pytest.mark.parametrize(
        "body",
        [
            {"deal_id": 1},
            {"subject": "  "},
            {"priority": "urgent"},
            {"reminder_minutes": 7},
            {"duration": 0},
            {"type_id": 999999},
            {"owner_id": 999999},
        ],
    )
    def test_invalid_patch(self, as_, company, activity, body):
        status = patch(as_("owner"), company, activity, body).status_code
        # `deal_id` is not in the schema: Ninja ignores it, so it must not change the deal.
        assert status == (200 if "deal_id" in body else 422)

    def test_deal_id_is_ignored(self, as_, company, activity, make_deal):
        other = make_deal(name="Other")
        patch(as_("owner"), company, activity, {"deal_id": other.pk})
        activity.refresh_from_db()
        assert activity.deal_id != other.pk


class TestDelete:
    @pytest.mark.parametrize("role", ["owner", "admin", "member"])
    def test_every_role_can_delete(self, as_, company, activity, role):
        client = as_(role)
        assert client.delete(detail_url(company, activity)).status_code == 204
        assert client.get(detail_url(company, activity)).status_code == 404
        assert Activity.all_objects.get(pk=activity.pk).deleted_at is not None


class TestList:
    @pytest.fixture
    def several(self, team, deal, make_deal, call, meeting):
        owner = team["owner"]
        other = make_deal(name="Other")
        make = lambda **kw: services.create_activity(actor=owner, **kw)  # noqa: E731
        a = make(
            deal_id=deal.pk,
            type_id=call.pk,
            subject="beta",
            due_date=date(2030, 3, 1),
            due_time=time(10),
            note="alpha note",
        )
        b = make(deal_id=deal.pk, type_id=call.pk, subject="Alpha", due_date=date(2030, 3, 1))
        c = make(
            deal_id=other.pk,
            type_id=meeting.pk,
            subject="gamma",
            due_date=date(2030, 1, 1),
            owner_id=team["member"].user_id,
        )
        services.update_activity(actor=owner, activity_id=c.pk, done=True)
        return {"a": a, "b": b, "c": c, "other": other}

    def test_every_role_can_read(self, as_, company, activity):
        assert as_("member").get(list_url(company)).json()["count"] == 1

    def test_default_ordering_is_due_with_all_day_first(self, as_, company, several):
        assert subjects(as_("owner"), company) == ["gamma", "Alpha", "beta"]

    def test_ordering(self, as_, company, several):
        client = as_("owner")
        assert subjects(client, company, {"ordering": "-due"}) == ["beta", "Alpha", "gamma"]
        assert subjects(client, company, {"ordering": "subject"}) == ["Alpha", "beta", "gamma"]
        assert subjects(client, company, {"ordering": "-created_at"}) == ["gamma", "Alpha", "beta"]

    def test_search(self, as_, company, several):
        client = as_("owner")
        assert sorted(subjects(client, company, {"search": "alpha"})) == ["Alpha", "beta"]
        assert subjects(client, company, {"search": "gamma"}) == ["gamma"]

    def test_filters(self, as_, team, company, several, deal, call, meeting):
        client = as_("owner")
        assert sorted(subjects(client, company, {"deal_id": deal.pk})) == ["Alpha", "beta"]
        assert subjects(client, company, {"done": "true"}) == ["gamma"]
        assert len(subjects(client, company, {"done": "false"})) == 2
        services.update_activity(actor=team["owner"], activity_id=several["a"].pk, pinned=True)
        assert subjects(client, company, {"pinned": "true"}) == ["beta"]
        assert subjects(client, company, {"pinned": "false"}) == ["gamma", "Alpha"]
        assert subjects(client, company, {"due_before": "2030-02-01"}) == ["gamma"]
        assert subjects(client, company, {"due_after": "2030-02-01"}) == ["Alpha", "beta"]
        assert subjects(client, company, {"owner_id": team["member"].user_id}) == ["gamma"]
        assert subjects(client, company, {"type_id": meeting.pk}) == ["gamma"]
        person_id = deal.person_id
        assert len(subjects(client, company, {"person_id": person_id})) == 3
        assert subjects(client, company, {"corporation_id": 999999}) == []
        assert subjects(client, company, {"created_after": "2999-01-01T00:00:00Z"}) == []

    def test_pagination(self, as_, company, several):
        page = as_("owner").get(list_url(company), {"page_size": 2}).json()
        assert page["count"] == 3
        assert len(page["results"]) == 2
        assert page["next"]
        assert as_("owner").get(list_url(company), {"page": 9}).status_code == 404

    def test_queries_do_not_grow(
        self, as_, company, several, deal, call, team, django_assert_num_queries
    ):
        client = as_("owner")
        client.get(list_url(company))
        with CaptureQueriesContext(connection) as before:
            client.get(list_url(company))
        for i in range(5):
            services.create_activity(
                actor=team["owner"],
                deal_id=deal.pk,
                type_id=call.pk,
                subject=f"s{i}",
                due_date=date(2030, 5, 1),
            )
        with CaptureQueriesContext(connection) as after:
            client.get(list_url(company))
        assert len(after) == len(before)


# ---------- the deal's next pending activity ----------


def deals_url(company) -> str:
    return f"/api/companies/{company.pk}/deals"


@pytest.fixture
def owner_client(team, make_api_client):
    return make_api_client(team["owner"].user)


@pytest.fixture
def add(team, call):
    def _add(deal, due_date, due_time=None, **kw):
        return services.create_activity(
            actor=team["owner"],
            deal_id=deal.pk,
            type_id=call.pk,
            subject="s",
            due_date=due_date,
            due_time=due_time,
            **kw,
        )

    return _add


def next_of(owner_client, company, deal):
    out = owner_client.get(f"{deals_url(company)}/{deal.pk}").json()
    listed = next(
        d for d in owner_client.get(deals_url(company)).json()["results"] if d["id"] == deal.pk
    )
    assert (listed["next_activity_date"], listed["next_activity_time"]) == (
        out["next_activity_date"],
        out["next_activity_time"],
    )
    return out["next_activity_date"], out["next_activity_time"]


def test_none(owner_client, company, deal):
    assert next_of(owner_client, company, deal) == (None, None)


def test_earliest_wins_and_all_day_comes_first(owner_client, company, deal, add):
    add(deal, date(2030, 2, 1))
    add(deal, date(2030, 1, 5), time(15))
    add(deal, date(2030, 1, 5), time(9))
    assert next_of(owner_client, company, deal) == ("2030-01-05", "09:00:00")
    add(deal, date(2030, 1, 5))  # all-day, same day
    assert next_of(owner_client, company, deal) == ("2030-01-05", None)


def test_done_and_deleted_are_ignored(owner_client, company, deal, add, team):
    early = add(deal, date(2030, 1, 1))
    gone = add(deal, date(2030, 1, 2))
    add(deal, date(2030, 1, 3), time(8))
    services.update_activity(actor=team["owner"], activity_id=early.pk, done=True)
    services.delete_activity(actor=team["owner"], activity_id=gone.pk)
    assert next_of(owner_client, company, deal) == ("2030-01-03", "08:00:00")


def test_right_after_creating_and_completing_through_the_api(owner_client, company, deal, call):
    body = {"deal_id": deal.pk, "type_id": call.pk, "subject": "x", "due_date": "2030-04-01"}
    created = owner_client.post(list_url(company), body, content_type=JSON).json()
    assert next_of(owner_client, company, deal) == ("2030-04-01", None)
    owner_client.patch(f"{list_url(company)}/{created['id']}", {"done": True}, content_type=JSON)
    assert next_of(owner_client, company, deal) == (None, None)


def test_returned_by_deal_create_and_update(owner_client, company, deal, add):
    add(deal, date(2030, 1, 1))
    out = owner_client.patch(
        f"{deals_url(company)}/{deal.pk}", {"name": "Renamed"}, content_type=JSON
    ).json()
    assert out["next_activity_date"] == "2030-01-01"
    created = owner_client.post(
        deals_url(company),
        {
            "name": "New",
            "pipeline_id": deal.pipeline_id,
            "stage_id": deal.stage_id,
            "person_id": deal.person_id,
        },
        content_type=JSON,
    ).json()
    assert created["next_activity_date"] is None


def test_deal_list_query_count_is_constant(owner_client, company, deal, add, make_deal):
    owner_client.get(deals_url(company))  # warm up
    with CaptureQueriesContext(connection) as before:
        owner_client.get(deals_url(company))
    for i in range(4):
        extra = make_deal(name=f"d{i}")
        add(extra, date(2030, 1, 1 + i))
    with CaptureQueriesContext(connection) as after:
        owner_client.get(deals_url(company))
    assert len(after) == len(before)


class TestReminders:
    @pytest.fixture
    def reminded(self, team, deal, call):
        def make(**kw):
            return services.create_activity(
                actor=team["owner"],
                deal_id=deal.pk,
                type_id=call.pk,
                subject=kw.pop("subject", "R"),
                due_date=date(2030, 1, 10),
                due_time=kw.pop("due_time", time(10)),
                reminder_minutes=15,
                **kw,
            )

        return make

    def test_output_and_filter_and_ordering(self, as_, company, reminded):
        reminded(subject="late", due_time=time(18))
        early = reminded(subject="early", due_time=time(9))
        client = as_("owner")
        assert (
            client.get(detail_url(company, early))
            .json()["remind_at"]
            .startswith("2030-01-10T11:45:00")
        )
        q = {"ordering": "remind_at"}
        assert subjects(client, company, q)[:2] == ["early", "late"]
        q = {"remind_before": "2030-01-10T12:00:00Z"}
        assert subjects(client, company, q) == ["early"]

    def test_snooze_and_dismiss_need_a_token(self, client, company, reminded):
        act = reminded()
        for action in ("snooze", "dismiss"):
            url = f"{detail_url(company, act)}/{action}"
            assert client.post(url, {"minutes": 5}, content_type=JSON).status_code == 401

    def test_owner_snoozes_and_dismisses(self, as_, company, reminded):
        act = reminded()
        client = as_("owner")
        res = client.post(f"{detail_url(company, act)}/snooze", {"minutes": 10}, content_type=JSON)
        assert res.status_code == 200
        assert res.json()["remind_at"] != "2030-01-10T11:45:00Z"
        res = client.post(f"{detail_url(company, act)}/dismiss")
        assert (res.status_code, res.json()["remind_at"]) == (200, None)

    def test_other_member_is_403(self, as_, company, reminded):
        act = reminded()
        client = as_("admin")
        url = detail_url(company, act)
        assert client.post(f"{url}/snooze", {"minutes": 5}, content_type=JSON).status_code == 403
        assert client.post(f"{url}/dismiss").status_code == 403

    def test_other_tenant_is_404(self, as_, company, other_tenant):
        url = detail_url(company, other_tenant["activity"])
        client = as_("owner")
        assert client.post(f"{url}/snooze", {"minutes": 5}, content_type=JSON).status_code == 404
        assert client.post(f"{url}/dismiss").status_code == 404

    @pytest.mark.parametrize("body", [{"minutes": 7}, {}])
    def test_invalid_minutes_is_422(self, as_, company, reminded, body):
        url = f"{detail_url(company, reminded())}/snooze"
        assert as_("owner").post(url, body, content_type=JSON).status_code == 422
