from django.db import migrations

# Frozen copy of services.DEFAULT_TYPES at the time of writing: migrations must
# not import app code that can change later.
TYPES = (
    ("Ligação", "phone"),
    ("Reunião", "users"),
    ("Tarefa", "square-check"),
    ("Prazo", "flag"),
    ("E-mail", "mail"),
    ("WhatsApp", "message-circle"),
)


def seed_default_types(apps, schema_editor):
    """Give every company that has no activity type the default ones."""
    Company = apps.get_model("companies", "Company")
    ActivityType = apps.get_model("activities", "ActivityType")
    with_types = ActivityType.objects.values("company_id")
    for company in Company.objects.exclude(pk__in=with_types):
        ActivityType.objects.bulk_create(
            ActivityType(company=company, name=name, icon=icon, position=position)
            for position, (name, icon) in enumerate(TYPES)
        )


class Migration(migrations.Migration):
    dependencies = [("activities", "0001_initial")]

    operations = [migrations.RunPython(seed_default_types, migrations.RunPython.noop)]
