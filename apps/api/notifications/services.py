"""Customer emails. Always sent after the database transaction commits."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from content.render import plain_text
from invoicing.models import Invoice
from merchants.services import shipping_address_lines
from orders.models import Fulfilment, Order
from orders.services import email_access_code
from pricing.money import format_eur

from .mail import send_templated

log = logging.getLogger(__name__)


def order_link(order):
    base = settings.STOREFRONT_URL.rstrip("/")
    return f"{base}/bestellung/{order.number}?code={email_access_code(order)}"


def _order_context(order):
    return {
        "order": order,
        "link": order_link(order),
        "lines": [
            {"qty": line.qty, "title": line.title, "total": format_eur(line.line_gross_cents)}
            for line in order.lines.order_by("pk")
        ],
        "items_total": format_eur(order.gross_cents),
        "shipping": format_eur(order.shipping_cents) if order.shipping_cents else "kostenlos",
        "total": format_eur(order.total_cents),
        "address": shipping_address_lines(order.shipping_address),
    }


def send_order_confirmation(order):
    """Order confirmation with the invoice PDF attached (when issued). Sent once."""
    claimed = Order.objects.filter(pk=order.pk, confirmation_sent_at__isnull=True).update(
        confirmation_sent_at=timezone.now()
    )
    if not claimed:
        return

    def send():
        o = Order.objects.get(pk=order.pk)
        inv = o.invoices.filter(kind=Invoice.Kind.INVOICE).first()
        attachments = []
        if inv:
            attachments.append(
                (f"Rechnung-{inv.number}.pdf", inv.pdf.open("rb").read(), "application/pdf")
            )
        # The AGB and Widerruf versions in force when the order was placed.
        legal = [
            {"title": v.title, "html": v.html, "text": plain_text(v.body)}
            for v in (o.agb_version, o.withdrawal_version)
            if v
        ]
        try:
            send_templated(
                "notifications/email/order_confirmation",
                f"Ihre Bestellung {o.number} bei Klarfon",
                o.email,
                {**_order_context(o), "invoice": inv, "legal": legal},
                attachments,
            )
        except Exception:
            log.exception("Order confirmation failed for %s", o.number)

    transaction.on_commit(send)


def send_shipment_notice(fulfilment):
    """One email per shipment, with carrier, tracking number and the order link."""

    def send():
        f = Fulfilment.objects.select_related("order").get(pk=fulfilment.pk)
        siblings = list(f.order.fulfilments.order_by("pk").values_list("pk", flat=True))
        context = {
            **_order_context(f.order),
            "f": f,
            "index": siblings.index(f.pk) + 1,
            "count": len(siblings),
            "items": [{"qty": line.qty, "title": line.title} for line in f.lines.order_by("pk")],
        }
        try:
            send_templated(
                "notifications/email/shipment",
                f"Ihre Bestellung {f.order.number}: Sendung "
                f"{context['index']} von {context['count']} ist unterwegs",
                f.order.email,
                context,
            )
        except Exception:
            log.exception("Shipment notice failed for fulfilment %s", f.pk)

    transaction.on_commit(send)


def alert_team(subject, body):
    to = settings.TEAM_ALERT_EMAIL
    if not to:
        log.warning("TEAM_ALERT_EMAIL not set: %s", subject)
        return

    def send():
        try:
            send_mail(f"[Klarfon] {subject}", body, settings.DEFAULT_FROM_EMAIL, [to])
        except Exception:
            log.exception("Team alert failed: %s", subject)

    transaction.on_commit(send)


def send_refund_notice(refund, *, invoices):
    """Tell the customer what was refunded, with the cancellation and new invoice."""
    invoice_ids = [inv.pk for inv in invoices]

    def send():
        from payments.models import Refund

        r = Refund.objects.select_related("order").get(pk=refund.pk)
        o = r.order
        attachments = [
            (
                f"{'Stornorechnung' if inv.kind == Invoice.Kind.CANCELLATION else 'Rechnung'}"
                f"-{inv.number}.pdf",
                inv.pdf.open("rb").read(),
                "application/pdf",
            )
            for inv in Invoice.objects.filter(pk__in=invoice_ids).order_by("pk")
        ]
        context = {
            **_order_context(o),
            "refund": r,
            "amount": format_eur(r.amount_cents),
            "items": [
                {"qty": rl.qty, "title": rl.order_line.title, "total": format_eur(rl.amount_cents)}
                for rl in r.lines.select_related("order_line").order_by("pk")
            ],
            "shipping_back": format_eur(r.shipping_cents) if r.shipping_cents else "",
        }
        try:
            send_templated(
                "notifications/email/refund",
                f"Erstattung zu Ihrer Bestellung {o.number}",
                o.email,
                context,
                attachments,
            )
        except Exception:
            log.exception("Refund notice failed for refund %s", r.pk)

    transaction.on_commit(send)


def send_refund_failed_notice(refund):
    """Stripe could not pay a refund back to the card; we will pay it another way."""

    def send():
        from payments.models import Refund

        r = Refund.objects.select_related("order").get(pk=refund.pk)
        o = r.order
        try:
            send_templated(
                "notifications/email/refund_failed",
                f"Ihre Erstattung zu Bestellung {o.number}",
                o.email,
                {**_order_context(o), "refund": r, "amount": format_eur(r.amount_cents)},
            )
        except Exception:
            log.exception("Refund failure notice failed for refund %s", r.pk)

    transaction.on_commit(send)
