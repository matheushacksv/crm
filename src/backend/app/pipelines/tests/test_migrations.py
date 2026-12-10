import importlib

import pytest
from django.apps import apps

from app.companies.models import Company
from app.pipelines import services
from app.pipelines.models import Pipeline, Stage

pytestmark = pytest.mark.django_db

migration = importlib.import_module(
    "app.pipelines.migrations.0002_default_pipeline_for_existing_companies"
)


def test_frozen_defaults_match_the_service():
    assert migration.PIPELINE_NAME == services.DEFAULT_PIPELINE_NAME
    assert migration.STAGES == services.DEFAULT_STAGES


def test_seeds_only_companies_without_a_live_pipeline(company):
    seeded = Company.objects.create(name="Has one")
    services.create_default_pipeline(seeded)
    dead = Company.objects.create(name="Only a deleted one")
    services.soft_delete_pipeline(services.create_default_pipeline(dead))

    migration.seed_default_pipelines(apps, None)

    assert Pipeline.objects.filter(company=seeded).count() == 1
    for target in (company, dead):
        pipeline = Pipeline.objects.get(company=target)
        assert pipeline.name == migration.PIPELINE_NAME
        assert Stage.objects.filter(pipeline=pipeline).count() == len(migration.STAGES)
