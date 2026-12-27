"""Runs before the app starts: waits for the database, saves it, then brings it up to date."""

import time
from datetime import UTC, datetime

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import OperationalError, connection
from django.db.migrations.executor import MigrationExecutor

from moneylamp.backup import save
from moneylamp.people.models import User
from moneylamp.people.services import first_link


class Command(BaseCommand):
    help = "Make the database ready for this version."

    def handle(self, *args, **options):
        self._wait()
        executor = MigrationExecutor(connection)
        started = bool(executor.loader.applied_migrations)
        if started and executor.migration_plan(executor.loader.graph.leaf_nodes()):
            path = save(f"before-update-{datetime.now(UTC):%Y-%m-%d-%H%M%S}")
            self.stdout.write(f"Saved everything in {path} before the update.")
        call_command("migrate", interactive=False, verbosity=0)
        if not User.objects.exists():
            self.stdout.write(f"\nOpen this to create the first account:\n{first_link()}\n")
        else:
            self.stdout.write(f"Moneylamp is at {settings.APP_URL}")

    def _wait(self, seconds: int = 60) -> None:
        for _ in range(seconds):
            try:
                connection.ensure_connection()
                return
            except OperationalError:
                time.sleep(1)
        connection.ensure_connection()  # say what is wrong
