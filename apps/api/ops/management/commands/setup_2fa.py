import io

import qrcode
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Create (or replace) the authenticator app device of an admin user."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--no-qr", action="store_true", help="Print only the setup link.")

    def handle(self, username, no_qr=False, **options):
        try:
            user = get_user_model().objects.get(username=username)
        except get_user_model().DoesNotExist:
            raise CommandError(f"No user {username!r}.") from None
        TOTPDevice.objects.filter(user=user).delete()
        device = TOTPDevice.objects.create(user=user, name="Authenticator-App", confirmed=True)
        url = device.config_url
        if not no_qr:
            qr = qrcode.QRCode(border=1)
            qr.add_data(url)
            buf = io.StringIO()
            qr.print_ascii(out=buf, invert=True)
            self.stdout.write(buf.getvalue())
        self.stdout.write("Scan the code with an authenticator app, or enter this link:")
        self.stdout.write(url)
        self.stdout.write("Old devices of this user were removed. Do not share this output.")
