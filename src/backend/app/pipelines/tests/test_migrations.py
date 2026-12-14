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
translation = importlib.import_module(
    "app.pipelines.migrations.0003_default_pipeline_in_portuguese"
)


def test_frozen_defaults_match_the_service():
    """0002 seeded the English defaults; 0003 turns exactly those into today's."""
    assert translation.PIPELINE == (migration.PIPELINE_NAME, services.DEFAULT_PIPELINE_NAME)
    assert [old for old, _ in translation.STAGES] == [name for name, _ in migration.STAGES]
    assert [new for _, new in translation.STAGES] == [name for name, _ in services.DEFAULT_STAGES]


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


def english_pipeline(company, name="Sales"):
    pipeline = Pipeline.objects.create(company=company, name=name)
    for position, (stage, _) in enumerate(translation.STAGES):
        Stage.objects.create(company=company, pipeline=pipeline, name=stage, position=position)
    return pipeline


def stage_names(pipeline):
    return list(
        Stage.objects.filter(pipeline=pipeline).order_by("position").values_list("name", flat=True)
    )


def test_translates_the_untouched_default_pipeline_and_back(company):
    pipeline = english_pipeline(company)
    Stage.objects.filter(pipeline=pipeline, position=0).update(
        name="Lead"
    )  # renamed by the company

    translation.to_portuguese(apps, None)

    pipeline.refresh_from_db()
    assert pipeline.name == "Vendas"
    assert stage_names(pipeline) == [
        "Lead",
        "Contato feito",
        "Demo agendada",
        "Proposta feita",
        "Negociação iniciada",
    ]

    translation.to_english(apps, None)

    pipeline.refresh_from_db()
    assert pipeline.name == "Sales"
    assert stage_names(pipeline) == [
        "Lead",
        "Contact made",
        "Demo scheduled",
        "Proposal made",
        "Negotiations started",
    ]


def test_keeps_the_pipeline_name_when_vendas_is_taken(company):
    pipeline = english_pipeline(company)
    Pipeline.objects.create(company=company, name="Vendas")
    custom = english_pipeline(company, name="Pós-venda")

    translation.to_portuguese(apps, None)

    pipeline.refresh_from_db()
    assert pipeline.name == "Sales"
    assert stage_names(pipeline)[0] == "Qualificado"
    assert stage_names(custom)[0] == "Qualified"  # only pipelines still named Sales
