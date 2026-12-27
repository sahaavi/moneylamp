"""Only who runs the server can do this."""

from datetime import UTC, datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from moneylamp.backup import put_back, save
from moneylamp.book.models import Agent
from moneylamp.people.models import User
from moneylamp.problems import Problem


class Command(BaseCommand):
    help = "Put a backup back. Everybody signs in again and connects their agents again."

    def add_arguments(self, parser):
        parser.add_argument("file", type=Path, help="A name in the backup folder, or a path")
        parser.add_argument(
            "--replace", action="store_true", help="Also when people already use this app"
        )

    def handle(self, *args, file: Path, replace: bool, **options):
        path = settings.BACKUP_DIR / file  # a full path stays as it is
        if not path.is_file():
            raise CommandError(f"There is no file {path}.")
        if User.objects.exists():
            if not replace:
                raise CommandError("This app is in use. Add --replace to replace what is in it.")
            now = save(f"before-restore-{datetime.now(UTC):%Y-%m-%d-%H%M%S}")
            self.stdout.write(f"What was here is saved in {now}")
        try:
            with path.open("rb") as source:
                made_at = put_back(source)
        except Problem as problem:
            raise CommandError(f"{problem.message} Nothing was changed.") from problem
        self.stdout.write(f"Everything is back as it was on {made_at}.")
        # An agent that was removed after the backup must not come back with it.
        if Agent.objects.filter(removed_at=None).update(removed_at=timezone.now()):
            self.stdout.write("Connect your AI agents again, in Settings.")
