"""The day each entry was recorded. So far it came from the time zone that the book has now."""

from datetime import date

from django.db import migrations, models

FILL = """
UPDATE book_entry SET recorded_on = (first.at AT TIME ZONE book_book.time_zone)::date
FROM book_book, (
    SELECT entry_id, MIN(at) AS at FROM book_version
    JOIN book_action ON book_action.id = action_id GROUP BY entry_id
) AS first
WHERE first.entry_id = book_entry.id AND book_book.id = book_entry.book_id
"""


class Migration(migrations.Migration):
    dependencies = [("book", "0010_rows_to_check")]
    operations = [
        migrations.AddField(
            model_name="entry",
            name="recorded_on",
            field=models.DateField(default=date(1970, 1, 1)),
            preserve_default=False,
        ),
        migrations.RunSQL(FILL, migrations.RunSQL.noop),
    ]
