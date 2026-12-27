"""The one rule the database itself guards: the sides of every entry add up to zero."""

from django.db import migrations

CREATE = """
CREATE FUNCTION book_entry_balances() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    checked bigint := COALESCE(NEW.entry_id, OLD.entry_id);
    home numeric; own numeric; currencies int; owner bigint;
BEGIN
    SELECT COALESCE(SUM(home_amount), 0), COALESCE(SUM(amount), 0), COUNT(DISTINCT currency)
      INTO home, own, currencies FROM book_posting WHERE entry_id = checked;
    IF home <> 0 OR (currencies = 1 AND own <> 0) THEN
        RAISE EXCEPTION 'Entry % does not balance', checked USING ERRCODE = 'check_violation';
    END IF;
    SELECT book_id INTO owner FROM book_entry WHERE id = checked;
    IF EXISTS (
        SELECT 1 FROM book_posting p
        LEFT JOIN book_account a ON a.id = p.account_id
        LEFT JOIN book_category c ON c.id = p.category_id
        WHERE p.entry_id = checked
          AND (COALESCE(a.book_id, owner) <> owner OR COALESCE(c.book_id, owner) <> owner
               OR COALESCE(a.currency, p.currency) <> p.currency)
    ) THEN
        RAISE EXCEPTION 'Entry % uses another book or currency', checked
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER book_entry_balances
    AFTER INSERT OR UPDATE OR DELETE ON book_posting
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION book_entry_balances();
"""
DROP = """
DROP TRIGGER book_entry_balances ON book_posting;
DROP FUNCTION book_entry_balances();
"""


class Migration(migrations.Migration):
    dependencies = [("book", "0002_initial")]
    operations = [migrations.RunSQL(CREATE, DROP)]
