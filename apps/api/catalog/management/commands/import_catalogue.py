from django.core.management.base import BaseCommand, CommandError

from catalog.importer import import_catalogue


class Command(BaseCommand):
    help = "Check a catalogue CSV (ADR 0020); with --commit save it when no row fails."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--commit", action="store_true", help="Save the rows.")

    def handle(self, path, commit, **options):
        with open(path, "rb") as fileobj:
            result = import_catalogue(fileobj, commit=commit)
        if result.errors:
            lines = [f"Zeile {e.line}, {e.column}: {e.message}" for e in result.errors]
            raise CommandError("Nichts gespeichert.\n" + "\n".join(lines))
        verb = "Gespeichert" if commit else "Probelauf ohne Fehler, nichts gespeichert"
        self.stdout.write(f"{verb}: {result.created} neu, {result.updated} geändert.")
