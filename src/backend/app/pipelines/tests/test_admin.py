import pytest
from django.contrib import admin
from django.urls import reverse

from app.common.tests.admin_helpers import inline_data
from app.pipelines import services
from app.pipelines.admin import PipelineAdmin, StageAdmin
from app.pipelines.models import Pipeline, Stage

pytestmark = pytest.mark.django_db


@pytest.fixture
def spare(team):
    """A second pipeline, so tests can delete `pipeline` (the last one can't go)."""
    return services.create_pipeline(actor=team["owner"], name="Spare", stages=["A"])


@pytest.fixture
def pipeline(team) -> Pipeline:
    return services.create_pipeline(actor=team["owner"], name="Sales", stages=["Lead", "Won"])


def url(name, *args):
    return reverse(f"admin:pipelines_{name}", args=args)


def action(client, model, name, objs):
    return client.post(
        url(f"{model}_changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def test_registration():
    assert isinstance(admin.site._registry[Pipeline], PipelineAdmin)
    assert isinstance(admin.site._registry[Stage], StageAdmin)


def test_pages_load(admin_client, pipeline):
    stage = pipeline.stages.first()
    for name, args in [
        ("pipeline_changelist", ()),
        ("pipeline_add", ()),
        ("pipeline_change", (pipeline.pk,)),
        ("stage_changelist", ()),
        ("stage_add", ()),
        ("stage_change", (stage.pk,)),
    ]:
        assert admin_client.get(url(name, *args)).status_code == 200, name


def test_changelist_shows_stage_count(admin_client, pipeline):
    response = admin_client.get(url("pipeline_changelist"))
    assert response.context["cl"].result_list[0]._stages_count == 2


@pytest.mark.parametrize("term", ["Sales", "Acme"])
def test_pipeline_search(admin_client, pipeline, term):
    response = admin_client.get(url("pipeline_changelist"), {"q": term})
    assert list(response.context["cl"].result_list) == [pipeline]


def test_pipeline_search_miss(admin_client, pipeline):
    response = admin_client.get(url("pipeline_changelist"), {"q": "zzz"})
    assert not response.context["cl"].result_list


@pytest.mark.parametrize("term", ["Lead", "Sales", "Acme"])
def test_stage_search(admin_client, pipeline, term):
    response = admin_client.get(url("stage_changelist"), {"q": term})
    assert response.context["cl"].result_list


def test_deleted_filter(admin_client, team, pipeline):
    gone = services.create_pipeline(actor=team["owner"], name="Gone", stages=["x"])
    services.delete_pipeline(actor=team["owner"], pipeline_id=gone.pk)
    for value, expected in [("yes", [gone]), ("no", [pipeline]), ("", [gone, pipeline])]:
        response = admin_client.get(url("pipeline_changelist"), {"deleted": value})
        assert list(response.context["cl"].result_list) == expected


def test_deleted_rows_are_visible_and_editable(admin_client, team, pipeline, spare):
    services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
    assert admin_client.get(url("pipeline_change", pipeline.pk)).status_code == 200
    response = admin_client.get(url("stage_changelist"))
    assert len(response.context["cl"].result_list) == 3


def test_hard_delete_is_disabled(admin_client, pipeline):
    assert admin_client.get(url("pipeline_delete", pipeline.pk)).status_code == 403
    stage = pipeline.stages.first()
    assert admin_client.get(url("stage_delete", stage.pk)).status_code == 403
    response = admin_client.get(url("pipeline_changelist"))
    assert "delete_selected" not in dict(response.context["action_form"].fields["action"].choices)


def test_soft_delete_and_restore_pipeline(admin_client, pipeline, spare):
    action(admin_client, "pipeline", "soft_delete_selected", [pipeline])
    assert list(Pipeline.objects.all()) == [spare]
    assert list(Stage.objects.all()) == list(spare.stages.all())
    assert Stage.all_objects.count() == 3
    action(admin_client, "pipeline", "restore_selected", [pipeline])
    assert Pipeline.objects.count() == 2
    assert Stage.objects.count() == 3


def test_restore_name_clash_is_reported(admin_client, team, pipeline, spare):
    services.delete_pipeline(actor=team["owner"], pipeline_id=pipeline.pk)
    services.create_pipeline(actor=team["owner"], name="Sales", stages=["S"])
    response = action(admin_client, "pipeline", "restore_selected", [pipeline])
    assert "already exists" in response.content.decode()
    assert Pipeline.all_objects.get(pk=pipeline.pk).is_deleted


def test_soft_delete_last_stage_reports_error(admin_client, team):
    single = services.create_pipeline(actor=team["owner"], name="One", stages=["Only"])
    response = action(admin_client, "stage", "soft_delete_selected", list(single.stages.all()))
    assert "at least one stage" in response.content.decode()
    assert Stage.objects.count() == 1


def test_restore_stage_of_deleted_pipeline_reports_error(admin_client, team, pipeline, spare):
    stage = pipeline.stages.first()
    services.soft_delete_pipeline(pipeline)
    response = action(admin_client, "stage", "restore_selected", [stage])
    assert "Restore the pipeline first" in response.content.decode()


def test_restore_pipeline_keeps_separately_deleted_stages(admin_client, team, pipeline):
    first = pipeline.stages.first()
    services.delete_stage(actor=team["owner"], pipeline_id=pipeline.pk, stage_id=first.pk)
    action(admin_client, "pipeline", "soft_delete_selected", [pipeline])
    action(admin_client, "pipeline", "restore_selected", [pipeline])
    assert list(Stage.objects.values_list("name", flat=True)) == ["Won"]


def test_inline_cannot_hard_delete(admin_client, pipeline):
    response = admin_client.get(url("pipeline_change", pipeline.pk))
    assert not response.context["inline_admin_formsets"][0].formset.can_delete


def test_soft_delete_and_restore_stage(admin_client, pipeline):
    stage = pipeline.stages.first()
    action(admin_client, "stage", "soft_delete_selected", [stage])
    assert Stage.objects.count() == 1
    action(admin_client, "stage", "restore_selected", [stage])
    assert Stage.objects.count() == 2


def test_add_pipeline_with_inline_stage(admin_client, company):
    data = {"company": company.pk, "name": "Support"}
    data.update(
        inline_data(
            "stages",
            [{"name": "Open", "position": 0, "probability": 50, "rotting_days": 5}],
            initial=0,
        )
    )
    response = admin_client.post(url("pipeline_add"), data)
    assert response.status_code == 302, (
        getattr(response, "context", None) and response.context["errors"]
    )
    stage = Stage.objects.get(name="Open")
    assert stage.company == company
    assert stage.pipeline.name == "Support"


def test_add_stage_from_another_company_is_rejected(admin_client, pipeline, make_user):
    from app.companies.models import Company

    globex = Company.objects.create(name="Globex")
    response = admin_client.post(
        url("stage_add"),
        {
            "company": globex.pk,
            "pipeline": pipeline.pk,
            "name": "Leak",
            "position": 0,
            "probability": 100,
        },
    )
    assert response.status_code == 200
    assert not Stage.objects.filter(name="Leak").exists()


def test_duplicate_name_is_rejected_by_form(admin_client, pipeline):
    response = admin_client.post(
        url("pipeline_add"),
        {"company": pipeline.company_id, "name": "Sales", **inline_data("stages", [], 0)},
    )
    assert response.status_code == 200
    assert Pipeline.objects.count() == 1


def test_soft_delete_stage_with_deals_reports_error(admin_client, team, pipeline, spare):
    from app.deals import services as deal_services
    from app.people import services as people_services

    stage = pipeline.stages.get(position=0)
    person = people_services.create_person(actor=team["owner"], name="Ann")
    deal_services.create_deal(
        actor=team["owner"],
        name="Big deal",
        pipeline_id=pipeline.pk,
        stage_id=stage.pk,
        person_id=person.pk,
    )
    response = action(admin_client, "stage", "soft_delete_selected", [stage])
    assert "stage has deals" in response.content.decode()
    response = action(admin_client, "pipeline", "soft_delete_selected", [pipeline])
    assert "pipeline has deals" in response.content.decode()
    assert Stage.objects.filter(pk=stage.pk).exists()


def test_soft_delete_last_pipeline_reports_error(admin_client, pipeline):
    response = action(admin_client, "pipeline", "soft_delete_selected", [pipeline])
    assert "at least one pipeline" in response.content.decode()
    assert Pipeline.objects.filter(pk=pipeline.pk).exists()
