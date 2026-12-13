from django.core.management.base import BaseCommand, CommandError

from notifications.services import alert_team
from ops.backup import BackupFailed, run_backup


class Command(BaseCommand):
    help = "Dump the database, encrypt it with age and upload it to the backup bucket."

    def handle(self, *args, **options):
        try:
            key = run_backup()
        except BackupFailed as exc:
            alert_team(
                "Backup fehlgeschlagen",
                f"Die nächtliche Datenbanksicherung ist fehlgeschlagen.\n{exc}",
            )
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Backup stored: {key}")
