"""Merchant side of a fulfilment: magic link, emails, deadlines.

Emails are sent only after the surrounding transaction commits, so a rolled-back
payment never notifies anyone. A failed send leaves notified_at empty and the
deadline run tries again.
"""

import datetime as dt
import hashlib
import logging
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from orders.models import Fulfilment, FulfilmentPolicy
from orders.services import transition_fulfilment
from pricing.money import format_eur

log = logging.getLogger(__name__)
FS = Fulfilment.Status


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue_link(fulfilment):
    """Create a new link token for one fulfilment (replaces any older one)."""
    token = secrets.token_urlsafe(32)
    days = FulfilmentPolicy.current().link_valid_days
    fulfilment.access_token_hash = _hash(token)
    fulfilment.link_expires_at = fulfilment.created_at + dt.timedelta(days=days)
    fulfilment.save(update_fields=["access_token_hash", "link_expires_at"])
    return token


def link_url(token):
    return f"{settings.PUBLIC_API_URL.rstrip('/')}/haendler/auftrag/{token}/"


def find_fulfilment(token):
    if not token or len(token) < 40:
        return None
    return (
        Fulfilment.objects.select_related("order", "merchant")
        .filter(access_token_hash=_hash(token))
        .first()
    )


def deadline_for(fulfilment):
    hours = FulfilmentPolicy.current().timeout_after_hours
    return fulfilment.created_at + dt.timedelta(hours=hours)


def format_cents(cents):
    return format_eur(cents)


def email_context(fulfilment, token):
    lines = [
        {
            "qty": line.qty,
            "title": line.title,
            "sku": line.offer.merchant_sku,
            "unit": format_cents(line.purchase_unit_cents or 0),
            "total": format_cents((line.purchase_unit_cents or 0) * line.qty),
        }
        for line in fulfilment.lines.select_related("offer").order_by("pk")
    ]
    total = sum((line.purchase_unit_cents or 0) * line.qty for line in fulfilment.lines.all())
    return {
        "f": fulfilment,
        "order": fulfilment.order,
        "address": shipping_address_lines(fulfilment.order.shipping_address),
        "lines": lines,
        "purchase_total": format_cents(total),
        "deadline": timezone.localtime(deadline_for(fulfilment)),
        "link": link_url(token) if token else "",
    }


def shipping_address_lines(data):
    """Name and postal address only. Never email or phone."""
    if not data:
        return []
    addr = data.get("address") or {}
    city = " ".join(p for p in [addr.get("postal_code"), addr.get("city")] if p)
    return [
        p
        for p in [data.get("name"), addr.get("line1"), addr.get("line2"), city, addr.get("country")]
        if p
    ]


def _send(template, subject, to, context):
    if template == "team_alert":
        body = render_to_string("merchants/email/team_alert.txt", context)
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to])
        return
    from notifications.mail import send_templated

    send_templated(f"merchants/email/{template}", subject, to, context)


def _send_link_email(fulfilment_id, token, template, subject_prefix):
    f = Fulfilment.objects.select_related("order", "merchant").get(pk=fulfilment_id)
    try:
        _send(
            template,
            f"{subject_prefix} {f.order.number} von Klarfon",
            f.merchant.contact_email,
            email_context(f, token),
        )
    except Exception:
        log.exception("Merchant email failed for fulfilment %s", f.pk)
        return
    if template == "new_order":
        Fulfilment.objects.filter(pk=f.pk).update(notified_at=timezone.now())


def notify_new_fulfilments(order):
    """Give each new fulfilment of a paid order a link and email its merchant."""
    for f in order.fulfilments.filter(status=FS.AWAITING_MERCHANT, notified_at__isnull=True):
        _schedule_new_order_email(f)


def _schedule_new_order_email(f):
    token = issue_link(f)
    transaction.on_commit(lambda: _send_link_email(f.pk, token, "new_order", "Neuer Auftrag"))


def alert_team(fulfilment, problem):
    """Tell the team about a rejected or timed-out fulfilment. Nothing closes itself."""
    to = settings.TEAM_ALERT_EMAIL
    if not to:
        log.warning("TEAM_ALERT_EMAIL not set; fulfilment %s needs attention", fulfilment.pk)
        return
    context = {
        "f": fulfilment,
        "order": fulfilment.order,
        "problem": problem,
        "admin_url": f"{settings.PUBLIC_API_URL.rstrip('/')}"
        f"/admin/orders/fulfilment/{fulfilment.pk}/change/",
    }
    subject = f"[Klarfon] Auftrag {fulfilment.order.number}: {problem}"

    def send():
        try:
            _send("team_alert", subject, to, context)
        except Exception:
            log.exception("Team alert failed for fulfilment %s", fulfilment.pk)

    transaction.on_commit(send)


def process_deadlines(now=None):
    """Retry unsent emails, send one reminder, then time out. Run every few minutes."""
    now = now or timezone.now()
    policy = FulfilmentPolicy.current()
    remind_at = dt.timedelta(hours=policy.reminder_after_hours)
    timeout_at = dt.timedelta(hours=policy.timeout_after_hours)
    done = {"notified": 0, "reminded": 0, "timed_out": 0}
    for f in Fulfilment.objects.select_related("order", "merchant").filter(
        status=FS.AWAITING_MERCHANT
    ):
        with transaction.atomic():
            if f.notified_at is None:
                _schedule_new_order_email(f)
                done["notified"] += 1
            elif now >= f.created_at + timeout_at:
                transition_fulfilment(f, FS.TIMED_OUT, actor_label="deadline")
                alert_team(f, f"keine Rückmeldung von {f.merchant.name}")
                done["timed_out"] += 1
            elif now >= f.created_at + remind_at and f.reminded_at is None:
                # The raw token is not stored, so the reminder carries a fresh link.
                token = issue_link(f)
                Fulfilment.objects.filter(pk=f.pk).update(reminded_at=now)
                transaction.on_commit(
                    lambda f=f, token=token: _send_link_email(
                        f.pk, token, "reminder", "Erinnerung: Auftrag"
                    )
                )
                done["reminded"] += 1
    return done
