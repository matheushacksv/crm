from django.db import migrations

# Frozen copy of services.DEFAULT_PIPELINE_NAME / DEFAULT_STAGES at the time of
# writing: migrations must not import app code that can change later.
PIPELINE_NAME = "Sales"
STAGES = (
    ("Qualified", 10),
    ("Contact made", 20),
    ("Demo scheduled", 40),
    ("Proposal made", 60),
    ("Negotiations started", 80),
)


def seed_default_pipelines(apps, schema_editor):
    """Give every company that has no live pipeline the default one."""
    Company = apps.get_model("companies", "Company")
    Pipeline = apps.get_model("pipelines", "Pipeline")
    Stage = apps.get_model("pipelines", "Stage")
    with_pipeline = Pipeline.objects.filter(deleted_at__isnull=True).values("company_id")
    for company in Company.objects.exclude(pk__in=with_pipeline):
        pipeline = Pipeline.objects.create(company=company, name=PIPELINE_NAME)
        Stage.objects.bulk_create(
            Stage(
                company=company,
                pipeline=pipeline,
                name=name,
                probability=probability,
                position=position,
            )
            for position, (name, probability) in enumerate(STAGES)
        )


class Migration(migrations.Migration):
    dependencies = [
        ("companies", "0003_constraint_messages"),
        ("pipelines", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_default_pipelines, migrations.RunPython.noop),
    ]
