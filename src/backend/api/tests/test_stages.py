import pytest

from app.companies.models import Company, Role
from app.pipelines import services
from app.pipelines.models import Stage

pytestmark = pytest.mark.django_db


@pytest.fixture
def spare(team):
    """A second pipeline, so tests can delete `pipeline` (the last one can't go)."""
    return services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])


JSON = "application/json"
MANAGERS = ["owner", "admin"]


def stages_url(company, pipeline) -> str:
    return f"/api/companies/{company.pk}/pipelines/{pipeline.pk}/stages"


def stage_url(company, pipeline, stage) -> str:
    return f"{stages_url(company, pipeline)}/{stage.pk}"


def order_url(company, pipeline) -> str:
    return f"{stages_url(company, pipeline)}/order"


@pytest.fixture
def as_(team, make_api_client):
    return lambda key: make_api_client(team[key].user)


@pytest.fixture
def pipeline(team):
    return services.create_pipeline(
        actor=team["owner"], name="Sales", stages=["Lead", "Qualified", "Won"]
    )


@pytest.fixture
def stages(pipeline):
    return list(pipeline.stages.order_by("position"))


@pytest.fixture
def stranger(make_user, make_api_client):
    return make_api_client(make_user("stranger@example.com"))


@pytest.fixture
def other_pipeline(team):
    return services.create_pipeline(actor=team["owner"], name="Other", stages=["X", "Y"])


@pytest.fixture
def foreign(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("globex@example.com"), globex, Role.OWNER)
    pipeline = services.create_pipeline(actor=owner, name="Secret", stages=["A"])
    return globex, pipeline, pipeline.stages.get()


class TestAuth:
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_collection_needs_a_token(self, client, company, pipeline, method):
        assert getattr(client, method)(stages_url(company, pipeline)).status_code == 401

    @pytest.mark.parametrize("method", ["get", "patch", "delete"])
    def test_detail_needs_a_token(self, client, company, pipeline, stages, method):
        assert getattr(client, method)(stage_url(company, pipeline, stages[0])).status_code == 401

    def test_reorder_needs_a_token(self, client, company, pipeline):
        assert client.put(order_url(company, pipeline)).status_code == 401


class TestList:
    def test_member_reads_in_position_order(self, as_, company, pipeline, stages):
        response = as_("member").get(stages_url(company, pipeline))
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 3
        assert [s["name"] for s in body["results"]] == ["Lead", "Qualified", "Won"]
        assert body["results"][0]["pipeline_id"] == pipeline.pk

    def test_pagination(self, as_, company, pipeline):
        body = as_("owner").get(stages_url(company, pipeline), {"page_size": 2}).json()
        assert len(body["results"]) == 2
        assert body["next"] is not None

    def test_non_member_gets_404(self, stranger, company, pipeline):
        assert stranger.get(stages_url(company, pipeline)).status_code == 404

    def test_foreign_pipeline_is_404(self, as_, company, foreign):
        _, secret, _ = foreign
        assert as_("owner").get(stages_url(company, secret)).status_code == 404


class TestCreate:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed_appends_with_defaults(self, as_, company, pipeline, role):
        response = as_(role).post(
            stages_url(company, pipeline), {"name": " Lost "}, content_type=JSON
        )
        assert response.status_code == 201
        body = response.json()
        assert (body["name"], body["position"], body["probability"], body["rotting_days"]) == (
            "Lost",
            3,
            100,
            None,
        )

    def test_insert_at_position(self, as_, company, pipeline):
        response = as_("owner").post(
            stages_url(company, pipeline),
            {"name": "Mid", "position": 1, "probability": 40, "rotting_days": 5},
            content_type=JSON,
        )
        assert response.status_code == 201
        assert response.json()["position"] == 1
        names = [s.name for s in Stage.objects.filter(pipeline=pipeline)]
        assert names == ["Lead", "Mid", "Qualified", "Won"]

    def test_member_is_forbidden(self, as_, company, pipeline):
        response = as_("member").post(
            stages_url(company, pipeline), {"name": "X"}, content_type=JSON
        )
        assert response.status_code == 403

    def test_non_member_gets_404(self, stranger, company, pipeline):
        assert (
            stranger.post(
                stages_url(company, pipeline), {"name": "X"}, content_type=JSON
            ).status_code
            == 404
        )

    def test_foreign_pipeline_is_404(self, as_, company, foreign):
        _, secret, _ = foreign
        response = as_("owner").post(stages_url(company, secret), {"name": "X"}, content_type=JSON)
        assert response.status_code == 404

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": " "},
            {},
            {"name": "X", "probability": 101},
            {"name": "X", "probability": -1},
            {"name": "X", "rotting_days": 0},
            {"name": "X", "position": -1},
        ],
    )
    def test_invalid_input_is_422(self, as_, company, pipeline, payload):
        response = as_("owner").post(stages_url(company, pipeline), payload, content_type=JSON)
        assert response.status_code == 422


class TestDetail:
    def test_member_can_read(self, as_, company, pipeline, stages):
        response = as_("member").get(stage_url(company, pipeline, stages[1]))
        assert response.status_code == 200
        assert response.json()["name"] == "Qualified"

    def test_non_member_gets_404(self, stranger, company, pipeline, stages):
        assert stranger.get(stage_url(company, pipeline, stages[0])).status_code == 404

    def test_stage_of_another_pipeline_is_404(self, as_, company, pipeline, other_pipeline):
        other_stage = other_pipeline.stages.first()
        assert as_("owner").get(stage_url(company, pipeline, other_stage)).status_code == 404

    def test_foreign_stage_is_404(self, as_, company, pipeline, foreign):
        _, _, secret_stage = foreign
        assert as_("owner").get(stage_url(company, pipeline, secret_stage)).status_code == 404


class TestUpdate:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, pipeline, stages, role):
        response = as_(role).patch(
            stage_url(company, pipeline, stages[0]),
            {"name": " Cold ", "probability": 10, "rotting_days": 4},
            content_type=JSON,
        )
        assert response.status_code == 200
        body = response.json()
        assert (body["name"], body["probability"], body["rotting_days"]) == ("Cold", 10, 4)

    def test_partial_update_keeps_other_fields(self, as_, company, pipeline, stages):
        response = as_("owner").patch(
            stage_url(company, pipeline, stages[0]), {"probability": 20}, content_type=JSON
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Lead"
        assert response.json()["probability"] == 20

    def test_null_rotting_days_clears_it(self, as_, company, pipeline, stages):
        url = stage_url(company, pipeline, stages[0])
        as_("owner").patch(url, {"rotting_days": 4}, content_type=JSON)
        response = as_("owner").patch(url, {"rotting_days": None}, content_type=JSON)
        assert response.status_code == 200
        assert response.json()["rotting_days"] is None

    def test_member_is_forbidden(self, as_, company, pipeline, stages):
        response = as_("member").patch(
            stage_url(company, pipeline, stages[0]), {"name": "X"}, content_type=JSON
        )
        assert response.status_code == 403

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": None},
            {"probability": None},
            {"name": ""},
            {"probability": 101},
            {"rotting_days": 0},
        ],
    )
    def test_invalid_input_is_422(self, as_, company, pipeline, stages, payload):
        response = as_("owner").patch(
            stage_url(company, pipeline, stages[0]), payload, content_type=JSON
        )
        assert response.status_code == 422

    def test_position_is_not_editable_here(self, as_, company, pipeline, stages):
        response = as_("owner").patch(
            stage_url(company, pipeline, stages[0]), {"position": 2}, content_type=JSON
        )
        assert response.status_code == 200
        assert response.json()["position"] == 0

    def test_non_member_and_foreign_are_404(
        self, as_, stranger, company, pipeline, stages, foreign
    ):
        url = stage_url(company, pipeline, stages[0])
        assert stranger.patch(url, {"name": "X"}, content_type=JSON).status_code == 404
        _, _, secret_stage = foreign
        response = as_("owner").patch(
            stage_url(company, pipeline, secret_stage), {"name": "X"}, content_type=JSON
        )
        assert response.status_code == 404


class TestDelete:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed_and_renumbers(self, as_, company, pipeline, stages, role):
        assert as_(role).delete(stage_url(company, pipeline, stages[0])).status_code == 204
        body = as_("owner").get(stages_url(company, pipeline)).json()
        assert [(s["name"], s["position"]) for s in body["results"]] == [
            ("Qualified", 0),
            ("Won", 1),
        ]

    def test_member_is_forbidden(self, as_, company, pipeline, stages):
        assert as_("member").delete(stage_url(company, pipeline, stages[0])).status_code == 403

    def test_last_stage_is_409(self, as_, team, company):
        single = services.create_pipeline(actor=team["owner"], name="One", stages=["Only"])
        response = as_("owner").delete(stage_url(company, single, single.stages.get()))
        assert response.status_code == 409
        assert "at least one stage" in response.json()["detail"]

    def test_non_member_and_other_pipeline_are_404(
        self, stranger, as_, company, pipeline, stages, other_pipeline
    ):
        assert stranger.delete(stage_url(company, pipeline, stages[0])).status_code == 404
        other_stage = other_pipeline.stages.first()
        assert as_("owner").delete(stage_url(company, pipeline, other_stage)).status_code == 404


class TestReorder:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_allowed(self, as_, company, pipeline, stages, role):
        ids = [stages[2].pk, stages[0].pk, stages[1].pk]
        response = as_(role).put(
            order_url(company, pipeline), {"stage_ids": ids}, content_type=JSON
        )
        assert response.status_code == 200
        body = response.json()
        assert isinstance(body, list)
        assert [s["id"] for s in body] == ids
        assert [s["position"] for s in body] == [0, 1, 2]
        listed = as_("owner").get(stages_url(company, pipeline)).json()["results"]
        assert [s["id"] for s in listed] == ids

    def test_order_is_not_read_as_a_stage_id(self, as_, company, pipeline):
        # Routed to the reorder route (PUT only), not to `stages/{stage_id}`.
        assert as_("owner").get(order_url(company, pipeline)).status_code == 405

    def test_member_is_forbidden(self, as_, company, pipeline, stages):
        response = as_("member").put(
            order_url(company, pipeline),
            {"stage_ids": [s.pk for s in stages]},
            content_type=JSON,
        )
        assert response.status_code == 403

    def test_non_member_gets_404(self, stranger, company, pipeline, stages):
        response = stranger.put(
            order_url(company, pipeline),
            {"stage_ids": [s.pk for s in stages]},
            content_type=JSON,
        )
        assert response.status_code == 404

    def test_foreign_pipeline_is_404(self, as_, company, foreign):
        _, secret, secret_stage = foreign
        response = as_("owner").put(
            order_url(company, secret), {"stage_ids": [secret_stage.pk]}, content_type=JSON
        )
        assert response.status_code == 404

    def test_invalid_ids_are_422(self, as_, company, pipeline, stages, other_pipeline):
        a, b, c = (s.pk for s in stages)
        foreign_id = other_pipeline.stages.first().pk
        for ids in ([a, b], [a, b, c, foreign_id], [a, a, b, c], []):
            response = as_("owner").put(
                order_url(company, pipeline), {"stage_ids": ids}, content_type=JSON
            )
            assert response.status_code == 422, ids
        response = as_("owner").put(order_url(company, pipeline), {}, content_type=JSON)
        assert response.status_code == 422


class TestDeleteGuardedByDeals:
    @pytest.fixture
    def deal_in_first_stage(self, team, pipeline, stages):
        from app.deals import services as deal_services
        from app.people import services as people_services

        person = people_services.create_person(actor=team["owner"], name="Ann")
        return deal_services.create_deal(
            actor=team["owner"],
            name="Big deal",
            pipeline_id=pipeline.pk,
            stage_id=stages[0].pk,
            person_id=person.pk,
        )

    def test_stage_with_deals_is_409(self, as_, company, pipeline, stages, deal_in_first_stage):
        response = as_("owner").delete(stage_url(company, pipeline, stages[0]))
        assert response.status_code == 409
        assert response.json() == {"detail": "This stage has deals. Move or delete them first."}

    def test_pipeline_with_deals_is_409(self, as_, company, pipeline, deal_in_first_stage, spare):
        response = as_("owner").delete(f"/api/companies/{company.pk}/pipelines/{pipeline.pk}")
        assert response.status_code == 409
        assert response.json() == {"detail": "This pipeline has deals. Move or delete them first."}


class TestDeleteMovingDeals:
    @pytest.fixture
    def deal(self, team, pipeline, stages):
        from app.deals import services as deal_services
        from app.people import services as people_services

        person = people_services.create_person(actor=team["owner"], name="Ann")
        return deal_services.create_deal(
            actor=team["owner"],
            name="Big deal",
            pipeline_id=pipeline.pk,
            stage_id=stages[0].pk,
            person_id=person.pk,
        )

    def delete(self, client, company, pipeline, stage, target):
        return client.delete(f"{stage_url(company, pipeline, stage)}?move_to_stage_id={target}")

    @pytest.mark.parametrize("role", MANAGERS)
    def test_moves_deals_and_records_history(self, as_, company, pipeline, stages, deal, role):
        response = self.delete(as_(role), company, pipeline, stages[0], stages[1].pk)
        assert response.status_code == 204
        deal.refresh_from_db()
        assert deal.stage_id == stages[1].pk
        history = as_("owner").get(f"/api/companies/{company.pk}/deals/{deal.pk}/stage-history")
        assert [e["stage_id"] for e in history.json()] == [stages[0].pk, stages[1].pk]

    def test_member_is_forbidden(self, as_, company, pipeline, stages, deal):
        assert (
            self.delete(as_("member"), company, pipeline, stages[0], stages[1].pk).status_code
            == 403
        )

    def test_same_stage_is_422(self, as_, company, pipeline, stages, deal):
        response = self.delete(as_("owner"), company, pipeline, stages[0], stages[0].pk)
        assert response.status_code == 422

    def test_other_pipeline_and_other_tenant_targets_are_404(
        self, as_, company, pipeline, stages, deal, other_pipeline, foreign
    ):
        owner = as_("owner")
        target = other_pipeline.stages.first().pk
        assert self.delete(owner, company, pipeline, stages[0], target).status_code == 404
        assert self.delete(owner, company, pipeline, stages[0], foreign[2].pk).status_code == 404

    def test_without_target_still_409(self, as_, company, pipeline, stages, deal):
        assert as_("owner").delete(stage_url(company, pipeline, stages[0])).status_code == 409
