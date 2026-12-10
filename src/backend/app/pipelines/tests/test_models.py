import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from app.pipelines.models import Pipeline, Stage

pytestmark = pytest.mark.django_db


@pytest.fixture
def pipeline(company) -> Pipeline:
    return Pipeline.objects.create(company=company, name="Sales")


@pytest.fixture
def other_company(db):
    from app.companies.models import Company

    return Company.objects.create(name="Globex")


def test_str(pipeline):
    stage = Stage.objects.create(company=pipeline.company, pipeline=pipeline, name="Won")
    assert str(pipeline) == "Sales"
    assert str(stage) == "Won"


def test_stage_defaults(pipeline):
    stage = Stage.objects.create(company=pipeline.company, pipeline=pipeline, name="New")
    assert (stage.position, stage.probability, stage.rotting_days) == (0, 100, None)
    assert stage.owner is None


def test_probability_check_constraint(pipeline):
    stage = Stage.objects.create(company=pipeline.company, pipeline=pipeline, name="New")
    with pytest.raises(IntegrityError), transaction.atomic():
        Stage.objects.filter(pk=stage.pk).update(probability=101)


def test_probability_validators(pipeline):
    stage = Stage(company=pipeline.company, pipeline=pipeline, name="New", probability=101)
    with pytest.raises(ValidationError) as exc:
        stage.full_clean()
    assert "probability" in exc.value.message_dict


def test_cross_tenant_pipeline_is_rejected(pipeline, other_company):
    stage = Stage(company=other_company, pipeline=pipeline, name="Leak")
    with pytest.raises(ValidationError) as exc:
        stage.save()
    assert "pipeline" in exc.value.message_dict
    assert not Stage.all_objects.exists()


def test_alive_name_is_unique_per_company(pipeline, other_company):
    with pytest.raises(IntegrityError), transaction.atomic():
        Pipeline.objects.create(company=pipeline.company, name="Sales")
    Pipeline.objects.create(company=other_company, name="Sales")  # other tenant is fine


def test_unique_name_validation_message(pipeline):
    duplicate = Pipeline(company=pipeline.company, name="Sales")
    with pytest.raises(ValidationError, match="already exists"):
        duplicate.full_clean()


def test_deleted_pipeline_frees_the_name(pipeline):
    pipeline.soft_delete()
    again = Pipeline.objects.create(company=pipeline.company, name="Sales")
    assert again.pk != pipeline.pk


def test_default_manager_hides_deleted(pipeline):
    pipeline.soft_delete()
    assert not Pipeline.objects.exists()
    assert Pipeline.all_objects.filter(pk=pipeline.pk).exists()
