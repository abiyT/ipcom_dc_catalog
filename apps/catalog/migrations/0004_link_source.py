from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("catalog", "0003_standard_templates")]

    operations = [
        migrations.AddField(
            model_name="historicallink",
            name="source_cell",
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name="historicallink",
            name="source_text",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="link",
            name="source_cell",
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name="link",
            name="source_text",
            field=models.TextField(blank=True),
        ),
    ]
