from django.db import migrations

# Frozen copies (migrations must not import app code): English default -> pt-BR.
PIPELINE = ("Sales", "Vendas")
STAGES = (
    ("Qualified", "Qualificado"),
    ("Contact made", "Contato feito"),
    ("Demo scheduled", "Demo agendada"),
    ("Proposal made", "Proposta feita"),
    ("Negotiations started", "Negociação iniciada"),
)


def rename(apps, pipeline_names, stage_names):
    """Renames only what still has the default name: anything the company renamed stays."""
    Pipeline = apps.get_model("pipelines", "Pipeline")
    Stage = apps.get_model("pipelines", "Stage")
    old, new = pipeline_names
    for pipeline in Pipeline.objects.filter(name=old, deleted_at__isnull=True):
        # Pipeline names are unique per company: keep the old one if the new one is taken.
        taken = Pipeline.objects.filter(
            company_id=pipeline.company_id, name=new, deleted_at__isnull=True
        )
        if not taken.exists():
            pipeline.name = new
            pipeline.save(update_fields=["name"])
        for stage_old, stage_new in stage_names:
            Stage.objects.filter(pipeline=pipeline, name=stage_old).update(name=stage_new)


def to_portuguese(apps, schema_editor):
    rename(apps, PIPELINE, STAGES)


def to_english(apps, schema_editor):
    rename(apps, PIPELINE[::-1], [pair[::-1] for pair in STAGES])


class Migration(migrations.Migration):
    dependencies = [
        ("pipelines", "0002_default_pipeline_for_existing_companies"),
    ]

    operations = [
        migrations.RunPython(to_portuguese, to_english),
    ]
