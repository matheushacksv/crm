from django.db import migrations

# Frozen copy of services.DEFAULT_LOST_REASONS at the time of writing: migrations must
# not import app code that can change later.
REASONS = (
    "Preço",
    "Concorrência",
    "Sem resposta",
    "Sem orçamento",
    "Sem interesse",
    "Momento errado",
    "Desqualificado",
    "Outro",
)


def seed_default_reasons(apps, schema_editor):
    """Give every company that has no lost reason the default ones."""
    Company = apps.get_model("companies", "Company")
    LostReason = apps.get_model("deals", "LostReason")
    with_reasons = LostReason.objects.values("company_id")
    for company in Company.objects.exclude(pk__in=with_reasons):
        LostReason.objects.bulk_create(
            LostReason(company=company, name=name, position=position)
            for position, name in enumerate(REASONS)
        )


class Migration(migrations.Migration):
    dependencies = [("deals", "0004_lostreason_deal_lost_note")]

    operations = [migrations.RunPython(seed_default_reasons, migrations.RunPython.noop)]
