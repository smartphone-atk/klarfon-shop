"""Delete data that is no longer needed (ADR 0016). Orders, invoices, the audit log
and withdrawal declarations are kept: they fall under the retention duties for
business records. The periods below are to be confirmed by the lawyer."""

import datetime as dt

from django.contrib.sessions.models import Session
from django.db import transaction
from django.utils import timezone

from cart.models import Cart
from cart.services import COOKIE_MAX_AGE
from orders.models import Fulfilment

# The cart cookie is issued once and lives 30 days; after that nobody can reach the cart.
CART_DAYS = COOKIE_MAX_AGE // 86400 + 1
# Expired merchant links still show "Link abgelaufen" for this long, then the hash goes.
MERCHANT_LINK_DAYS = 90


def purge(dry_run=False, now=None):
    now = now or timezone.now()
    carts = Cart.objects.filter(created_at__lt=now - dt.timedelta(days=CART_DAYS))
    links = Fulfilment.objects.exclude(access_token_hash="").filter(
        link_expires_at__lt=now - dt.timedelta(days=MERCHANT_LINK_DAYS)
    )
    sessions = Session.objects.filter(expire_date__lt=now)
    counts = {"carts": carts.count(), "merchant links": links.count(), "sessions": sessions.count()}
    if not dry_run:
        with transaction.atomic():
            carts.delete()  # lines go with them
            links.update(access_token_hash="")
            sessions.delete()
    return counts
