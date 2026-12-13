"""What needs a person in the admin (ADR 0023): shipments waiting or overdue, rejected
or timed-out shipments not refunded yet, refund problems, withdrawals and their returns
(ADR 0027), and paid orders without an invoice. Read-only; the admin start page and
/admin/offen/ show it."""

import datetime as dt

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from .models import Fulfilment, FulfilmentPolicy, Order

FS = Fulfilment.Status
FAILED_REFUNDS_SHOWN_DAYS = 30

GROUPS = [
    ("overdue", "Bestätigt, aber nach Frist nicht versendet"),
    ("to_refund", "Abgelehnt oder abgelaufen, noch nicht erstattet"),
    ("refunds_manual_due", "Manuell zu erstatten (Stripe-Erstattung nachträglich fehlgeschlagen)"),
    ("returns_ready", "Rücksendung erhalten oder nachgewiesen, noch nicht erstattet"),
    ("corrections_blocked", "Erstattet, Rechnungskorrektur blockiert"),
    ("refunds_failed", "Erstattung fehlgeschlagen (letzte 30 Tage)"),
    ("withdrawals_open", "Widerruf ohne Rücksendung"),
    ("returns_expected", "Rücksendung unterwegs"),
    ("refunds_pending", "Erstattung wartet auf Stripe"),
    ("no_invoice", "Bezahlt, aber ohne Rechnung"),
    ("awaiting", "Warten auf Bestätigung des Händlers"),
]


def needs_attention(now=None):
    from invoicing.models import Invoice
    from payments.models import Refund
    from payments.refunds import refundable
    from withdrawals.models import Return, WithdrawalRequest

    now = now or timezone.now()
    deadline = dt.timedelta(hours=FulfilmentPolicy.current().timeout_after_hours)
    shipments = Fulfilment.objects.select_related("order", "merchant").order_by("created_at")
    paid = [Order.Status.PAID, Order.Status.COMPLETED]

    to_refund = []
    for f in shipments.filter(status__in=[FS.REJECTED, FS.TIMED_OUT], order__status__in=paid):
        left = refundable(f.order)
        if any(left[line.pk] for line in f.lines.all()):
            to_refund.append(f)

    refunds = Refund.objects.select_related("order").order_by("created_at")
    invoices = Invoice.objects.filter(order=OuterRef("pk"))
    returns = Return.objects.select_related(
        "order", "withdrawal", "fulfilment__merchant", "refund"
    ).order_by("withdrawal__received_at", "pk")
    unrefunded = returns.exclude(status=Return.Status.REFUNDED) | returns.filter(
        status=Return.Status.REFUNDED, refund__status=Refund.Status.FAILED
    )
    ready = Q(status=Return.Status.RECEIVED) | ~Q(proof="")
    return {
        "refunds_manual_due": list(refunds.filter(status=Refund.Status.MANUAL_DUE)),
        "returns_ready": list(unrefunded.filter(ready)),
        "returns_expected": list(unrefunded.exclude(ready)),
        "withdrawals_open": list(
            WithdrawalRequest.objects.select_related("order")
            .filter(handled=False, returns__isnull=True)
            .order_by("received_at")
        ),
        "awaiting": list(shipments.filter(status=FS.AWAITING_MERCHANT)),
        "overdue": list(shipments.filter(status=FS.CONFIRMED, created_at__lte=now - deadline)),
        "to_refund": to_refund,
        "refunds_pending": list(refunds.filter(status=Refund.Status.PENDING)),
        "refunds_failed": list(
            refunds.filter(
                status=Refund.Status.FAILED,
                created_at__gte=now - dt.timedelta(days=FAILED_REFUNDS_SHOWN_DAYS),
            )
        ),
        "corrections_blocked": list(
            refunds.filter(status=Refund.Status.SUCCEEDED, settled_at__isnull=True)
        ),
        "no_invoice": list(
            Order.objects.filter(status__in=paid).exclude(Exists(invoices)).order_by("created_at")
        ),
    }
