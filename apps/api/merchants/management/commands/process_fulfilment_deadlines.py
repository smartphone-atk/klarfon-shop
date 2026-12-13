from django.core.management.base import BaseCommand

from merchants.services import process_deadlines


class Command(BaseCommand):
    help = "Retry merchant emails, send reminders and time out unconfirmed fulfilments."

    def handle(self, *args, **options):
        done = process_deadlines()
        self.stdout.write(", ".join(f"{k}: {v}" for k, v in done.items()))
