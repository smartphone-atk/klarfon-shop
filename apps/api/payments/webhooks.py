import logging

from django.db import IntegrityError, transaction

from cart.services import clear_for_order
from invoicing.services import InvoiceBlocked, issue_invoice
from merchants.services import notify_new_fulfilments
from notifications.services import alert_team, send_order_confirmation
from orders.models import Order
from orders.services import mark_paid_and_split, transition_order

from .models import Payment, WebhookEvent

log = logging.getLogger(__name__)

PAID_EVENTS = {"checkout.session.completed", "checkout.session.async_payment_succeeded"}
REFUND_EVENTS = {"refund.updated", "refund.failed"}
CANCEL_EVENTS = {"checkout.session.expired", "checkout.session.async_payment_failed"}


def handle_event(event):
    """Process a verified event exactly once. `event` is the parsed JSON dict."""
    try:
        with transaction.atomic():
            _, created = WebhookEvent.objects.get_or_create(
                stripe_event_id=event["id"], defaults={"type": event["type"]}
            )
            if not created:
                return "duplicate"
            return _dispatch(event)
    except IntegrityError:
        # A concurrent delivery of the same event won the insert.
        return "duplicate"


def _dispatch(event):
    etype = event["type"]
    if etype in REFUND_EVENTS:
        return _refund_update(event["data"]["object"])
    if etype not in PAID_EVENTS | CANCEL_EVENTS:
        return "ignored"

    session = event["data"]["object"]
    order = _find_order(session)
    if order is None:
        log.warning("Stripe event %s: no matching order", event["id"])
        return "no_order"

    if etype in CANCEL_EVENTS:
        if order.status == Order.Status.PENDING_PAYMENT:
            transition_order(order, Order.Status.CANCELLED, actor_label="stripe")
        return "cancelled"

    if etype == "checkout.session.completed" and session.get("payment_status") != "paid":
        return "awaiting_async_payment"

    if session.get("amount_total") != order.total_cents or session.get("currency") != "eur":
        # Never release goods for a mismatched amount.
        log.error("Stripe event %s: amount mismatch for order %s", event["id"], order.number)
        alert_team(
            f"Zahlung für {order.number} passt nicht zum Bestellbetrag",
            f"Stripe-Ereignis {event['id']}: bezahlt {session.get('amount_total')} "
            f"{session.get('currency')}, erwartet {order.total_cents} eur (Cent).\n"
            "Die Bestellung bleibt unbezahlt. Bitte in Stripe prüfen.",
        )
        return "amount_mismatch"

    shipping = (session.get("collected_information") or {}).get("shipping_details")
    mark_paid_and_split(
        order,
        payment_intent=session.get("payment_intent") or "",
        shipping_address=shipping,
        billing_address=_billing(session),
        actor_label="stripe",
    )
    intent = session.get("payment_intent") or ""
    if intent:
        Payment.objects.get_or_create(
            stripe_payment_intent=intent,
            defaults={"order": order, "amount_cents": session["amount_total"], "currency": "EUR"},
        )
    else:
        log.warning("Stripe event %s: paid session without payment intent", event["id"])
    clear_for_order(order)
    notify_new_fulfilments(order)  # emails go out after this transaction commits
    try:
        # Same transaction as the payment: a rollback also releases the invoice number.
        issue_invoice(order)
    except InvoiceBlocked as exc:
        log.error("Invoice for %s blocked: %s", order.number, exc)
        alert_team(
            f"Rechnung für {order.number} nicht erstellt",
            f"{exc}\nBitte prüfen und die Rechnung über die Verwaltung erstellen.",
        )
    send_order_confirmation(order)
    return "paid"


def _billing(session):
    details = session.get("customer_details") or {}
    if not details.get("address"):
        return None
    # Name and postal address only; the email stays on the order itself.
    return {"name": details.get("name") or "", "address": details["address"]}


def _find_order(session):
    number = (session.get("metadata") or {}).get("order_number")
    if not number:
        return None
    order = Order.objects.filter(number=number).first()
    if order is None or order.stripe_session_id != session.get("id"):
        return None
    return order


def _refund_update(obj):
    """Stripe finished (or failed) a refund it first reported as pending (ADR 0022)."""
    from .models import Refund
    from .refunds import apply_stripe_status

    refund = Refund.objects.filter(stripe_refund_id=obj.get("id", "")).first()
    if refund is None:
        return "no_refund"
    apply_stripe_status(
        refund,
        obj.get("status", ""),
        failure_reason=obj.get("failure_reason") or "",
        actor_label="stripe",
    )
    return "refund"
