from django.core.management.base import BaseCommand

from merchantfeed.sync import google_session, missing_settings, sync


class Command(BaseCommand):
    help = "Push sellable products to Google Merchant Center (Merchant API v1)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Build and count, send nothing.")

    def handle(self, *args, dry_run=False, **options):
        missing = missing_settings()
        if missing and not dry_run:
            self.stdout.write("Merchant Center sync not configured, missing: " + ", ".join(missing))
            return
        report = sync(session=None if dry_run else google_session(), dry_run=dry_run)
        self.stdout.write(", ".join(f"{k}: {v}" for k, v in report.items()))
