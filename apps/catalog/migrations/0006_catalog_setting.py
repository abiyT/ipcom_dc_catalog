"""App settings an administrator changes in the app: the QR code address (S10 amendment v2).

One row, never deleted, with change history whose reason is required, like every catalog table
(the rules of 0002_database_rules are applied to the two new tables here).
"""

import django.db.models.deletion
import simple_history.models
from django.conf import settings
from django.db import migrations, models

TABLES = ("catalog_catalogsetting", "catalog_historicalcatalogsetting")

FORWARD = [
    *(
        f"CREATE TRIGGER catalog_no_delete BEFORE DELETE ON {table} "
        "FOR EACH ROW EXECUTE FUNCTION catalog_no_delete()"
        for table in TABLES
    ),
    "ALTER TABLE catalog_historicalcatalogsetting ADD CONSTRAINT "
    "catalog_historicalcatalogsetting_reason_not_empty CHECK (btrim(history_change_reason) <> '')",
]
REVERSE = [
    "ALTER TABLE catalog_historicalcatalogsetting DROP CONSTRAINT IF EXISTS "
    "catalog_historicalcatalogsetting_reason_not_empty",
    *(f"DROP TRIGGER IF EXISTS catalog_no_delete ON {table}" for table in TABLES),
]


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0005_trigram"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CatalogSetting",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "qr_base_url",
                    models.CharField(blank=True, max_length=200, verbose_name="QR code address"),
                ),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("id", 1)), name="catalog_setting_single_row"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="HistoricalCatalogSetting",
            fields=[
                (
                    "id",
                    models.BigIntegerField(
                        auto_created=True, blank=True, db_index=True, verbose_name="ID"
                    ),
                ),
                (
                    "qr_base_url",
                    models.CharField(blank=True, max_length=200, verbose_name="QR code address"),
                ),
                ("history_change_reason", models.TextField()),
                ("history_id", models.AutoField(primary_key=True, serialize=False)),
                ("history_date", models.DateTimeField(db_index=True)),
                (
                    "history_type",
                    models.CharField(
                        choices=[("+", "Created"), ("~", "Changed"), ("-", "Deleted")], max_length=1
                    ),
                ),
                (
                    "history_user",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "historical catalog setting",
                "verbose_name_plural": "historical catalog settings",
                "ordering": ("-history_date", "-history_id"),
                "get_latest_by": ("history_date", "history_id"),
            },
            bases=(simple_history.models.HistoricalChanges, models.Model),
        ),
        migrations.RunSQL(FORWARD, REVERSE),
    ]
