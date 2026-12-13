from django.core.management.base import BaseCommand

from ops.retention import purge


class Command(BaseCommand):
    help = "Delete old carts, expired merchant links and sessions (orders and invoices stay)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only count, delete nothing.")

    def handle(self, *args, dry_run=False, **options):
        counts = purge(dry_run=dry_run)
        prefix = "Would delete" if dry_run else "Deleted"
        self.stdout.write(f"{prefix}: " + ", ".join(f"{k}: {v}" for k, v in counts.items()))
