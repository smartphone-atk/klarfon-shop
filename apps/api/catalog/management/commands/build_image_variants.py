from django.core.management.base import BaseCommand

from catalog.models import PartImage


class Command(BaseCommand):
    help = "Create the WebP copies for product images that do not have them yet."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="Rebuild every image.")
        parser.add_argument(
            "--clean-originals",
            action="store_true",
            help="Also re-save every original upright and without metadata (GPS, camera).",
        )

    def handle(self, *args, **options):
        done = 0
        for img in PartImage.objects.order_by("pk"):
            if options["clean_originals"]:
                img.clean_stored_original()  # new file name, so the copies follow
                done += 1
            elif options["all"] or img.variants_source != img.image.name:
                img.rebuild_variants()
                done += 1
        self.stdout.write(f"Images processed: {done}")
