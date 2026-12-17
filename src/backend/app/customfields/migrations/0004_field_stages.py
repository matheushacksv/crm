from django.db import migrations, models


def set_required_from_stages(apps, schema_editor):
    """Old meaning: a non-empty set was the "required in" set."""
    for name in ("FieldDefinition", "StandardDealField"):
        model = apps.get_model("customfields", name)
        with_stages = model._base_manager.filter(stages__isnull=False).distinct()
        model._base_manager.filter(pk__in=with_stages.values("pk")).update(
            is_required=True, all_stages=False
        )


def clear_stages_when_not_required(apps, schema_editor):
    """The old model has no way to say "not required": drop the sets of such rows."""
    for name in ("FieldDefinition", "StandardDealField"):
        model = apps.get_model("customfields", name)
        for row in model._base_manager.exclude(is_required=True, all_stages=False):
            row.stages.clear()


class Migration(migrations.Migration):
    dependencies = [
        ("customfields", "0003_fieldgroup_fielddefinition_group_and_more"),
    ]

    operations = [
        migrations.RenameField("fielddefinition", "required_stages", "stages"),
        migrations.RenameField("standarddealfield", "required_stages", "stages"),
        migrations.AddField(
            "fielddefinition", "is_required", models.BooleanField(default=False)
        ),
        migrations.AddField("fielddefinition", "all_stages", models.BooleanField(default=True)),
        migrations.AddField(
            "standarddealfield", "is_required", models.BooleanField(default=False)
        ),
        migrations.AddField("standarddealfield", "all_stages", models.BooleanField(default=True)),
        migrations.RunPython(set_required_from_stages, clear_stages_when_not_required),
    ]
