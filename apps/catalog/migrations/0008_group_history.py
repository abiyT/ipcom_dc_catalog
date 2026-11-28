"""Group history written before S12 into changes for the change log (S12, plan step 2).

Import rows ("… (import #n, row r)") become one change per import; other rows group by the
same user and reason, each within 60 seconds of the previous one. Action, object, racks and
links are worked out as for new changes (apps.catalog.changes.group_history).
"""

from django.db import migrations


def group(apps, schema_editor):
    from apps.catalog.changes import group_history

    group_history(apps)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0007_change_sets"),
    ]

    operations = [
        migrations.RunPython(group, migrations.RunPython.noop),
    ]
