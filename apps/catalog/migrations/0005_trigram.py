"""Enable PostgreSQL trigram matching for search's "closest labels" (S08). No model changes."""

from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("catalog", "0004_link_source")]

    operations = [TrigramExtension()]
