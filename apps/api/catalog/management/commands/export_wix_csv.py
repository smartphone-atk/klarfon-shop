from django.core.management.base import BaseCommand

from catalog.wix_export import wix_csv


class Command(BaseCommand):
    help = "Write the active catalogue as a Wix Stores import CSV (new product catalog)."

    def add_arguments(self, parser):
        parser.add_argument("path", help="Where to write the CSV, e.g. wix-produkte.csv")
        parser.add_argument(
            "--no-media",
            action="store_true",
            help="Leave photos out (until the image URLs are public).",
        )

    def handle(self, *args, path, no_media=False, **options):
        text = wix_csv(media=not no_media)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        products = sum(1 for line in text.splitlines() if ",PRODUCT," in line)
        self.stdout.write(f"{products} Produkte nach {path} geschrieben.")
