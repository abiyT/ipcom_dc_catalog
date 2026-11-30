"""Record the standard templates in history (S14 amendment v2).

The standard rack and panel templates were seeded by migration 0003 (S02) without history rows,
so an edit to them could not be reverted: there was nothing to go back to. This records each
rack template, template panel and panel template that has no history as created, with its
current values, in one change "Edit template · Standard templates". Nothing else changes.
"""

from django.db import migrations
from django.utils import timezone

REASON = "Standard templates from the PRD, seeded in S02; recorded in history by migration 0010"
MODELS = ("PanelTemplate", "RackTemplate", "RackTemplateSlot")


def record(apps, schema_editor):
    Change = apps.get_model("catalog", "Change")
    missing = {}
    for name in MODELS:
        model = apps.get_model("catalog", name)
        historical = apps.get_model("catalog", f"Historical{name}")
        known = set(historical.objects.values_list("id", flat=True))
        missing[name] = [obj for obj in model.objects.order_by("pk") if obj.pk not in known]
    if not any(missing.values()):
        return
    now = timezone.now()
    # bulk_create: no save signals, which would ask for a change reason (as in 0008).
    (change,) = Change.objects.bulk_create(
        [
            Change(
                created_at=now,
                reason=REASON,
                action="edit_template",
                subject="Standard templates",
            )
        ]
    )
    for name in MODELS:
        model = apps.get_model("catalog", name)
        historical = apps.get_model("catalog", f"Historical{name}")
        historical.objects.bulk_create(
            [
                historical(
                    **{f.attname: getattr(obj, f.attname) for f in model._meta.concrete_fields},
                    history_date=now,
                    history_type="+",
                    history_change_reason=REASON,
                    history_change=change.pk,
                )
                for obj in missing[name]
            ]
        )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0009_grow")]

    operations = [migrations.RunPython(record, migrations.RunPython.noop)]
