"""Which value of an investment is its start. What is there stays as it was, until it changes."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("book", "0011_entry_recorded_on")]
    operations = [
        migrations.AddField(
            model_name="entry", name="starts", field=models.BooleanField(null=True)
        ),
    ]
