from django.core.management.base import BaseCommand, CommandError

from ops.preflight import TARGETS, run_checks

LABELS = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}


class Command(BaseCommand):
    help = "Check settings and data before a staging rehearsal or a launch."

    def add_arguments(self, parser):
        parser.add_argument("--for", dest="target", required=True, choices=TARGETS)

    def handle(self, *args, target, **options):
        results = run_checks(target)
        for r in results:
            self.stdout.write(f"{LABELS[r.level]}  {r.name}: {r.message}")
        failed = sum(r.level == "fail" for r in results)
        warned = sum(r.level == "warn" for r in results)
        summary = f"{len(results)} checks for {target}: {failed} failed, {warned} warnings."
        if failed:
            raise CommandError(summary)
        self.stdout.write(summary)
