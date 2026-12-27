from django.core.management.base import BaseCommand

from moneylamp.backup import save_daily


class Command(BaseCommand):
    help = "Save everything in one file now. This also happens every day by itself."

    def handle(self, *args, **options):
        self.stdout.write(f"Saved {save_daily()}")
