import hashlib
import hmac
import secrets
from collections import defaultdict

from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from audit.services import record
from pricing.money import split_gross
from pricing.services import select_offer

from .models import Fulfilment, Order, OrderLine, ShippingPolicy

S, FS = Order.Status, Fulfilment.Status

ORDER_TRANSITIONS = {
    S.PENDING_PAYMENT: {S.PAID, S.CANCELLED},
    S.PAID: {S.COMPLETED, S.CANCELLED},
    S.COMPLETED: set(),
    S.CANCELLED: set(),
}

FULFILMENT_TRANSITIONS = {
    FS.AWAITING_MERCHANT: {FS.CONFIRMED, FS.REJECTED, FS.TIMED_OUT},
    FS.CONFIRMED: {FS.SHIPPED, FS.REJECTED},
    FS.SHIPPED: set(),
    FS.REJECTED: set(),
    FS.TIMED_OUT: set(),
}


class InvalidTransition(Exception):
    pass


class OrderError(Exception):
    pass


def transition_order(order, to, *, actor=None, actor_label=None):
    """The only way an order changes state. Every change is written to the audit log."""
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        if to not in ORDER_TRANSITIONS[locked.status]:
            raise InvalidTransition(f"Order {locked.number}: {locked.status} -> {to}")
        before = locked.status
        locked.status = to
        locked.save(update_fields=["status"])
        record(
            "order.status",
            locked,
            before={"status": before},
            after={"status": to},
            actor=actor,
            actor_label=actor_label,
        )
    order.status = to


def transition_fulfilment(fulfilment, to, *, actor=None, actor_label=None):
    """The only way a fulfilment changes state. Completes the order on the last shipment."""
    with transaction.atomic():
        locked = Fulfilment.objects.select_for_update().get(pk=fulfilment.pk)
        if to not in FULFILMENT_TRANSITIONS[locked.status]:
            raise InvalidTransition(f"Fulfilment {locked.pk}: {locked.status} -> {to}")
        before = locked.status
        locked.status = to
        now = timezone.now()
        if to == FS.CONFIRMED:
            locked.confirmed_at = now
        if to == FS.SHIPPED:
            locked.shipped_at = now
        locked.save()
        record(
            "fulfilment.status",
            locked,
            before={"status": before},
            after={"status": to},
            actor=actor,
            actor_label=actor_label,
        )
        if to == FS.SHIPPED:
            siblings = Fulfilment.objects.filter(order_id=locked.order_id)
            if not siblings.exclude(status=FS.SHIPPED).exists():
                transition_order(locked.order, S.COMPLETED, actor=actor, actor_label=actor_label)
    fulfilment.status = to


def create_pending_order(email, items):
    """Create an order with frozen line snapshots. `items` is a list of (Part, qty).

    Each line freezes the sale price, VAT rate, quality grade and the purchase price
    Klarfon owes the merchant, so later changes never alter this order.
    """
    if not items:
        raise OrderError("Order has no lines")
    today = timezone.localdate()
    from content.models import current as current_legal

    with transaction.atomic():
        order = Order.objects.create(
            email=email,
            agb_version=current_legal("agb"),
            withdrawal_version=current_legal("widerruf"),
        )
        gross = net = vat = 0
        for part, qty in items:
            if qty < 1:
                raise OrderError("Quantity must be at least 1")
            selected = select_offer(part, qty, on=today)
            if selected is None:
                raise OrderError(f"{part.slug} is not available in this quantity")
            offer, purchase = selected
            line = OrderLine.objects.create(
                order=order,
                part=part,
                offer=offer,
                qty=qty,
                title=part.title_de,
                unit_gross_cents=part.sale_price_gross_cents,
                vat_rate_bp=part.vat_rate_bp,
                quality_grade=offer.quality_grade,
                purchase_unit_cents=purchase.unit_cents,
                purchase_rule_ref=purchase.rule_ref,
            )
            line_net, line_vat = split_gross(line.line_gross_cents, line.vat_rate_bp)
            gross += line.line_gross_cents
            net += line_net
            vat += line_vat
        order.gross_cents, order.net_cents, order.vat_cents = gross, net, vat
        # Shipping VAT treatment is open with the tax advisor; the fee is 0 for now.
        order.shipping_cents = ShippingPolicy.current().shipping_for(gross)
        order.save(update_fields=["gross_cents", "net_cents", "vat_cents", "shipping_cents"])
    return order


def mark_paid_and_split(
    order, payment_intent="", shipping_address=None, *, billing_address=None, actor_label=None
):
    """Mark a pending order paid and create one fulfilment per merchant.

    Safe to call more than once: an order that is no longer pending is left as is.
    """
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != S.PENDING_PAYMENT:
            return order
        transition_order(order, S.PAID, actor_label=actor_label)
        order.stripe_payment_intent = payment_intent
        if shipping_address:
            order.shipping_address = shipping_address
        if billing_address:
            order.billing_address = billing_address
        order.save(update_fields=["stripe_payment_intent", "shipping_address", "billing_address"])

        by_merchant = defaultdict(list)
        for line in order.lines.select_related("offer"):
            by_merchant[line.offer.merchant_id].append(line)
        for merchant_id, lines in by_merchant.items():
            fulfilment, _ = Fulfilment.objects.get_or_create(order=order, merchant_id=merchant_id)
            OrderLine.objects.filter(pk__in=[line.pk for line in lines]).update(
                fulfilment=fulfilment
            )
    return order


def _hash(code):
    return hashlib.sha256(code.encode()).hexdigest()


def issue_access_code(order):
    """Create the guest access code for an order. Only its hash is stored."""
    code = secrets.token_urlsafe(32)
    order.access_token_hash = _hash(code)
    order.save(update_fields=["access_token_hash"])
    return code


def email_access_code(order):
    """Code for links in customer emails. Derived from SECRET_KEY, so nothing is stored;
    rotating SECRET_KEY invalidates old email links (the checkout code keeps working)."""
    return salted_hmac("klarfon.order-email-link", order.number, algorithm="sha256").hexdigest()


def find_order_by_code(number, code):
    """The order if the code matches its checkout code or its email code, else None."""
    if not code:
        return None
    order = Order.objects.filter(number=number).first()
    if order is None:
        return None
    if order.access_token_hash and hmac.compare_digest(order.access_token_hash, _hash(code)):
        return order
    if hmac.compare_digest(email_access_code(order), code):
        return order
    return None
