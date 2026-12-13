from django.core.management.base import BaseCommand, CommandError

from catalog.image_import import import_images


class Command(BaseCommand):
    help = "Check product photos in a ZIP (ADR 0021); with --commit save them when none fails."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--commit", action="store_true", help="Save the photos.")

    def handle(self, path, commit, **options):
        with open(path, "rb") as fileobj:
            result = import_images(fileobj, commit=commit)
        if result.errors:
            lines = [f"{e.name or 'ZIP'}: {e.message}" for e in result.errors]
            raise CommandError("Nichts gespeichert.\n" + "\n".join(lines))
        verb = "Gespeichert" if commit else "Probelauf ohne Fehler, nichts gespeichert"
        count = len(result.items)
        self.stdout.write(f"{verb}: {count} Bild{'' if count == 1 else 'er'}.")
