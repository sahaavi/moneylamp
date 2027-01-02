"""The day each entry was recorded. So far it came from the time zone that the book has now."""

from collections import defaultdict
from datetime import date
from zoneinfo import ZoneInfo

from django.db import migrations, models


def fill(apps, schema_editor):
    """Python works out the day, as in the app: PostgreSQL does not know every time zone."""
    versions = apps.get_model("book", "Version").objects.values_list(
        "entry", "entry__book__time_zone"
    )
    days = defaultdict(list)
    for entry, zone, first in versions.annotate(first=models.Min("action__at")):
        days[first.astimezone(ZoneInfo(zone)).date()].append(entry)
    entries = apps.get_model("book", "Entry").objects
    for day, recorded in days.items():
        entries.filter(pk__in=recorded).update(recorded_on=day)


class Migration(migrations.Migration):
    dependencies = [("book", "0010_rows_to_check")]
    operations = [
        migrations.AddField(
            model_name="entry",
            name="recorded_on",
            field=models.DateField(default=date(1970, 1, 1)),
            preserve_default=False,
        ),
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
