"""Refunds through Stripe (ADR 0022).

A person starts every refund in the admin. The refund is written first, then sent
to Stripe with an idempotency key, so a retry never pays twice. Only once Stripe
reports the money as refunded is the invoice corrected (cancellation and a new
invoice for what is kept), the order state updated and the customer told.
"""

import stripe
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from audit.services import record
from invoicing.services import InvoiceBlocked, correct_invoice, invoice_in_force
from orders.models import Fulfilment, Order, OrderLine
from orders.services import transition_order

from . import stripe_client
from .models import Refund, RefundLine

FS = Fulfilment.Status
OS = Order.Status
# Lines of these shipments can be refunded: returned after delivery, or never sent.
REFUNDABLE_FULFILMENT = {FS.SHIPPED, FS.REJECTED, FS.TIMED_OUT}
RS = Refund.Status
# Money that went back, or is owed back by hand after a late Stripe failure (ADR 0026).
REFUNDED = [RS.SUCCEEDED, RS.MANUAL_DUE, RS.MANUAL]
# Quantities taken by these cannot be refunded again.
COUNTING = [RS.PENDING, *REFUNDED]


class RefundError(Exception):
    pass


def refundable(order):
    """{order line id: quantity that can still be refunded}. Pending refunds count."""
    taken = dict(
        RefundLine.objects.filter(refund__order=order, refund__status__in=COUNTING)
        .values("order_line")
        .annotate(n=Sum("qty"))
        .values_list("order_line", "n")
    )
    return {line.pk: line.qty - taken.get(line.pk, 0) for line in order.lines.order_by("pk")}


def _shipping_taken(order):
    return order.refunds.filter(status__in=COUNTING, shipping_cents__gt=0).exists()


def create_refund(order, items, *, reason, shipping=False, actor=None):
    """Refund `items` [(OrderLine, qty)] of a paid order. Raises RefundError."""
    reason = (reason or "").strip()
    if not reason:
        raise RefundError("Bitte einen Grund angeben.")
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status not in (OS.PAID, OS.COMPLETED):
            raise RefundError(f"Bestellung {order.number} ist nicht bezahlt.")
        if not order.stripe_payment_intent:
            raise RefundError(f"Bestellung {order.number} hat keine Stripe-Zahlung.")
        left = refundable(order)
        wanted = {}
        for line, qty in items:
            if line.order_id != order.pk:
                raise RefundError("Diese Position gehört zu einer anderen Bestellung.")
            if qty < 1 or wanted.get(line.pk, 0) + qty > left.get(line.pk, 0):
                raise RefundError(f"„{line.title}“: höchstens {left.get(line.pk, 0)} erstattbar.")
            wanted[line.pk] = wanted.get(line.pk, 0) + qty
        if not wanted:
            raise RefundError("Keine Position gewählt.")
        lines = OrderLine.objects.select_related("fulfilment").in_bulk(list(wanted))
        for line in lines.values():
            if line.fulfilment is None or line.fulfilment.status not in REFUNDABLE_FULFILMENT:
                raise RefundError(f"„{line.title}“: Die Sendung ist noch offen.")
        everything = all(left[pk] == wanted.get(pk, 0) for pk in left)
        if shipping and _shipping_taken(order):
            raise RefundError("Der Versand ist schon erstattet.")
        # With the last line the shipping goes back too (unless it already has).
        shipping_cents = (
            order.shipping_cents if (shipping or everything) and not _shipping_taken(order) else 0
        )
        refund = Refund.objects.create(
            order=order,
            amount_cents=shipping_cents
            + sum(lines[pk].unit_gross_cents * qty for pk, qty in wanted.items()),
            shipping_cents=shipping_cents,
            reason=reason,
        )
        RefundLine.objects.bulk_create(
            RefundLine(
                refund=refund,
                order_line_id=pk,
                qty=qty,
                amount_cents=lines[pk].unit_gross_cents * qty,
            )
            for pk, qty in wanted.items()
        )
        record(
            "refund.create",
            refund,
            after={
                "order": order.number,
                "amount_cents": refund.amount_cents,
                "shipping_cents": shipping_cents,
                "lines": {str(pk): qty for pk, qty in wanted.items()},
                "reason": reason,
            },
            actor=actor,
        )
    # Outside the transaction: the refund row exists even if Stripe is slow or fails.
    try:
        result = stripe_client.create_refund(
            payment_intent=order.stripe_payment_intent,
            amount_cents=refund.amount_cents,
            idempotency_key=f"refund-{refund.pk}",
            metadata={"order_number": order.number, "refund": str(refund.pk)},
        )
    except stripe.StripeError as exc:
        _set_status(refund, Refund.Status.FAILED, error=str(exc)[:500], actor=actor)
        raise RefundError(f"Stripe hat die Erstattung abgelehnt: {exc}") from exc
    Refund.objects.filter(pk=refund.pk).update(stripe_refund_id=result["id"])
    refund.stripe_refund_id = result["id"]
    apply_stripe_status(refund, result["status"], actor=actor)
    refund.refresh_from_db()
    return refund


def _set_status(refund, status, *, error="", actor=None, actor_label=None):
    before = refund.status
    Refund.objects.filter(pk=refund.pk).update(status=status, error=error)
    refund.status, refund.error = status, error
    record(
        "refund.status",
        refund,
        before={"status": before},
        after={"status": status, "error": error},
        actor=actor,
        actor_label=actor_label,
    )


def apply_stripe_status(refund, stripe_status, *, failure_reason="", actor=None, actor_label=None):
    """Bring a refund in line with Stripe's status (from the API answer or a webhook)."""
    refund.refresh_from_db()
    if refund.status in (RS.MANUAL_DUE, RS.MANUAL):
        # Stripe already gave the money back to us; an older "succeeded" update that
        # arrives late changes nothing, a repeated failure neither.
        return
    if stripe_status in ("failed", "canceled") and refund.settled_at is not None:
        _late_failure(refund, stripe_status, failure_reason, actor, actor_label)
        return
    if stripe_status == "succeeded":
        if refund.status != Refund.Status.SUCCEEDED:
            _set_status(refund, Refund.Status.SUCCEEDED, actor=actor, actor_label=actor_label)
        try:
            _settle(refund, actor=actor, actor_label=actor_label)
        except InvoiceBlocked as exc:
            # The money is back; only the paperwork waits. Nothing of _settle was kept,
            # so it runs again with the next status update or by hand.
            record(
                "refund.correction_blocked",
                refund,
                after={"error": str(exc)},
                actor=actor,
                actor_label=actor_label,
            )
            from notifications.services import alert_team

            alert_team(
                f"Rechnungskorrektur für {refund.order.number} blockiert",
                f"Erstattung {refund.pk} ist ausgezahlt, aber die Rechnung konnte nicht "
                f"korrigiert werden: {exc}",
            )
    elif stripe_status in ("failed", "canceled"):
        if refund.status != Refund.Status.FAILED:
            _set_status(
                refund,
                Refund.Status.FAILED,
                error=f"Stripe: {stripe_status} {failure_reason}".strip(),
                actor=actor,
                actor_label=actor_label,
            )
            from notifications.services import alert_team

            alert_team(
                f"Erstattung für {refund.order.number} fehlgeschlagen",
                f"Stripe meldet {stripe_status} für {refund.stripe_refund_id} "
                f"({refund.amount_cents} Cent). Bitte im Stripe-Dashboard prüfen.",
            )
    # pending, requires_action: wait for the webhook.


def _settle(refund, *, actor=None, actor_label=None):
    """Once per refund: correct the invoice, update the order, tell the customer."""
    from notifications.services import send_refund_notice

    with transaction.atomic():
        claimed = Refund.objects.filter(pk=refund.pk, settled_at__isnull=True).update(
            settled_at=timezone.now()
        )
        if not claimed:
            return
        order = Order.objects.select_for_update().get(pk=refund.order_id)
        done = RefundLine.objects.filter(refund__order=order, refund__status__in=REFUNDED)
        refunded = dict(
            done.values("order_line").annotate(n=Sum("qty")).values_list("order_line", "n")
        )
        lines = list(order.lines.select_related("fulfilment").order_by("pk"))
        kept = [(li, li.qty - refunded.get(li.pk, 0)) for li in lines]
        kept = [(li, qty) for li, qty in kept if qty > 0]
        shipping_back = order.refunds.filter(status__in=REFUNDED, shipping_cents__gt=0).exists()
        storno = new = None
        if invoice_in_force(order) is not None:  # no invoice was issued: nothing to correct
            storno, new = correct_invoice(
                order,
                kept=kept,
                keep_shipping=not shipping_back,
                reason=f"Erstattung: {refund.reason}"[:300],
            )
        if not kept and order.status == OS.PAID:
            transition_order(order, OS.CANCELLED, actor=actor, actor_label=actor_label)
        elif order.status == OS.PAID:
            # Done when everything kept is shipped and nothing else is still on its way.
            fully_refunded = {li.fulfilment_id for li in lines} - {
                li.fulfilment_id for li, _ in kept
            }
            open_left = order.fulfilments.exclude(pk__in=fully_refunded).exclude(status=FS.SHIPPED)
            if not open_left.exists():
                transition_order(order, OS.COMPLETED, actor=actor, actor_label=actor_label)
        send_refund_notice(refund, invoices=[inv for inv in (storno, new) if inv])


def _late_failure(refund, stripe_status, failure_reason, actor, actor_label):
    """Stripe failed a refund after it had succeeded and was settled (ADR 0026).

    The cancellation, the new invoice and the order state stay: the customer is still
    owed the money, now by another way. The team records that payment by hand.
    """
    from notifications.services import alert_team, send_refund_failed_notice

    with transaction.atomic():
        Refund.objects.filter(pk=refund.pk).update(failure_reason=failure_reason[:50])
        refund.failure_reason = failure_reason[:50]
        _set_status(
            refund,
            RS.MANUAL_DUE,
            error=f"Stripe: {stripe_status} {failure_reason}".strip(),
            actor=actor,
            actor_label=actor_label,
        )
        alert_team(
            f"Erstattung für {refund.order.number} manuell erstatten",
            f"Stripe hat die Erstattung {refund.stripe_refund_id} ({refund.amount_cents} Cent) "
            f"nachträglich als {stripe_status} gemeldet ({failure_reason or 'ohne Grund'}). "
            "Das Geld liegt wieder im Stripe-Guthaben. Rechnungskorrektur und Bestellstatus "
            "bleiben. Bitte den Betrag auf anderem Weg erstatten und im Admin unter "
            "Erstattungen > Manuell erstattet erfassen.",
        )
        claimed = Refund.objects.filter(pk=refund.pk, failure_notice_sent_at__isnull=True).update(
            failure_notice_sent_at=timezone.now()
        )
        if claimed:
            send_refund_failed_notice(refund)


def record_manual_refund(refund, *, paid_on, method, reference, actor=None):
    """The team paid a refund back by another way after a late Stripe failure."""
    method, reference = (method or "").strip(), (reference or "").strip()
    if not method or not reference:
        raise RefundError("Bitte Weg und Referenz angeben.")
    with transaction.atomic():
        refund = Refund.objects.select_for_update().get(pk=refund.pk)
        if refund.status != RS.MANUAL_DUE:
            raise RefundError("Diese Erstattung ist nicht manuell offen.")
        Refund.objects.filter(pk=refund.pk).update(
            manual_paid_on=paid_on, manual_method=method[:50], manual_reference=reference[:200]
        )
        _set_status(refund, RS.MANUAL, actor=actor)
        record(
            "refund.manual",
            refund,
            after={
                "paid_on": paid_on.isoformat(),
                "method": method[:50],
                "reference": reference[:200],
                "amount_cents": refund.amount_cents,
            },
            actor=actor,
        )
    refund.refresh_from_db()
    return refund
