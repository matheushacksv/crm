from django.db import migrations

# Deals created before the stage history only know their current stage: one "created"
# event each, dated when they entered it. Deals that already have events are skipped.
BACKFILL = """
INSERT INTO deals_dealstageevent (pgh_created_at, pgh_label, pgh_obj_id, pipeline_id, stage_id)
SELECT COALESCE(d.stage_changed_at, d.created_at), 'created', d.id, d.pipeline_id, d.stage_id
FROM deals_deal d
WHERE NOT EXISTS (SELECT 1 FROM deals_dealstageevent e WHERE e.pgh_obj_id = d.id)
"""


class Migration(migrations.Migration):
    dependencies = [("deals", "0002_deal_stage_events")]

    operations = [migrations.RunSQL(BACKFILL, migrations.RunSQL.noop)]
