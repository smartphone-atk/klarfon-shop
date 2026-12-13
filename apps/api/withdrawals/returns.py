"""Returns after a withdrawal (ADR 0027).

The team announces which shipped parts go back; there is one return per shipment,
sent to Klarfon or to the merchant (ReturnPolicy, overridable per merchant). Once the
parts are back (merchant link or admin) or the customer has shown proof of sending,
the refund runs through the normal Stripe flow (ADR 0022) for exactly those lines.
"""

import datetime as dt
import hashlib
import logging
import secrets
from collections import defaultdict

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from audit.services import record
from catalog.models import Merchant
from orders.models import Fulfilment, OrderLine

from .models import Return, ReturnLine, ReturnPolicy

log = logging.getLogger(__name__)
FS = Fulfilment.Status
RS = Return.Status
DEST = ReturnPolicy.Destination
# §357 Abs. 1 BGB: refund within 14 days of receiving the declaration.
REFUND_DAYS = 14
LINK_VALID_DAYS = 30


class ReturnError(Exception):
    pass


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def destination_for(merchant):
    """(destination, address) for parts of this merchant. Raises ReturnError."""
    policy = ReturnPolicy.current()
    choice = merchant.return_to
    if choice == Merchant.ReturnTo.DEFAULT:
        destination = policy.default_destination
    elif choice == Merchant.ReturnTo.MERCHANT:
        destination = DEST.MERCHANT
    else:
        destination = DEST.KLARFON
    address = (
        merchant.return_address if destination == DEST.MERCHANT else policy.klarfon_address
    ).strip()
    if not address:
        who = merchant.name if destination == DEST.MERCHANT else "Klarfon"
        raise ReturnError(f"Keine Rücksendeadresse für {who} hinterlegt.")
    return destination, address


def refund_deadline(withdrawal):
    return timezone.localdate(withdrawal.received_at) + dt.timedelta(days=REFUND_DAYS)


def returnable(order):
    """{order line id: quantity that can still be announced as a return}."""
    from payments.refunds import refundable

    left = refundable(order)
    announced = dict(
        ReturnLine.objects.filter(ret__order=order)
        .exclude(ret__status=RS.REFUNDED)
        .values("order_line")
        .annotate(n=Sum("qty"))
        .values_list("order_line", "n")
    )
    result = {}
    for li in order.lines.select_related("fulfilment").order_by("pk"):
        shipped = li.fulfilment is not None and li.fulfilment.status == FS.SHIPPED
        result[li.pk] = max(left.get(li.pk, 0) - announced.get(li.pk, 0), 0) if shipped else 0
    return result


def create_returns(withdrawal, items, *, actor=None):
    """Announce returns for `items` [(OrderLine, qty)]: one per shipment. Emails go out
    after commit: the customer gets each address, each merchant is told."""
    order = withdrawal.order
    if order is None:
        raise ReturnError("Der Widerruf ist keiner Bestellung zugeordnet.")
    with transaction.atomic():
        left = returnable(order)
        wanted = defaultdict(int)
        for li, qty in items:
            if qty <= 0:
                continue
            if li.order_id != order.pk:
                raise ReturnError("Diese Position gehört zu einer anderen Bestellung.")
            if wanted[li.pk] + qty > left.get(li.pk, 0):
                raise ReturnError(f"„{li.title}“: höchstens {left.get(li.pk, 0)} zurücksendbar.")
            wanted[li.pk] += qty
        if not wanted:
            raise ReturnError("Keine Position gewählt.")
        lines = OrderLine.objects.select_related("fulfilment__merchant").in_bulk(list(wanted))
        by_shipment = defaultdict(list)
        for pk, qty in wanted.items():
            by_shipment[lines[pk].fulfilment].append((lines[pk], qty))
        returns, tokens = [], {}
        for fulfilment, shipment_lines in sorted(by_shipment.items(), key=lambda x: x[0].pk):
            destination, address = destination_for(fulfilment.merchant)
            ret = Return.objects.create(
                withdrawal=withdrawal,
                order=order,
                fulfilment=fulfilment,
                destination=destination,
                address=address,
            )
            ReturnLine.objects.bulk_create(
                ReturnLine(ret=ret, order_line=li, qty=qty) for li, qty in shipment_lines
            )
            if destination == DEST.MERCHANT:
                token = secrets.token_urlsafe(32)
                ret.access_token_hash = _hash(token)
                ret.link_expires_at = timezone.now() + dt.timedelta(days=LINK_VALID_DAYS)
                ret.save(update_fields=["access_token_hash", "link_expires_at"])
                tokens[ret.pk] = token
            record(
                "return.create",
                ret,
                after={
                    "withdrawal": withdrawal.reference,
                    "order": order.number,
                    "merchant": fulfilment.merchant_id,
                    "destination": destination,
                    "lines": {str(li.pk): qty for li, qty in shipment_lines},
                },
                actor=actor,
            )
            returns.append(ret)
        ids = [r.pk for r in returns]
        transaction.on_commit(lambda: _send_announcements(withdrawal.pk, ids, tokens))
    return returns


def link_url(token):
    return f"{settings.PUBLIC_API_URL.rstrip('/')}/haendler/ruecksendung/{token}/"


def find_return(token):
    if not token or len(token) < 40:
        return None
    return (
        Return.objects.select_related("withdrawal", "order", "fulfilment__merchant")
        .filter(access_token_hash=_hash(token))
        .first()
    )


def return_context(ret, token=None):
    return {
        "ret": ret,
        "withdrawal": ret.withdrawal,
        "order": ret.order,
        "merchant": ret.fulfilment.merchant,
        "address": ret.address.splitlines(),
        "to_merchant": ret.destination == DEST.MERCHANT,
        "lines": [
            {"qty": rl.qty, "title": rl.order_line.title, "sku": rl.order_line.offer.merchant_sku}
            for rl in ret.lines.select_related("order_line__offer").order_by("pk")
        ],
        "link": link_url(token) if token else "",
    }


def _send_announcements(withdrawal_id, return_ids, tokens):
    from notifications.mail import send_templated

    returns = list(
        Return.objects.filter(pk__in=return_ids)
        .select_related("withdrawal", "order", "fulfilment__merchant")
        .order_by("pk")
    )
    if not returns:
        return
    w = returns[0].withdrawal
    try:
        send_templated(
            "withdrawals/email/return_instructions",
            f"Rücksendung zu Ihrem Widerruf {w.reference}",
            w.email,
            {"withdrawal": w, "returns": [return_context(r) for r in returns]},
        )
    except Exception:
        log.exception("Return instructions failed for %s", w.reference)
    for r in returns:
        merchant = r.fulfilment.merchant
        try:
            send_templated(
                "withdrawals/email/return_notice",
                f"Rücksendung zu Auftrag {r.order.number} ({w.reference})",
                merchant.contact_email,
                return_context(r, tokens.get(r.pk)),
            )
        except Exception:
            log.exception("Return notice to merchant %s failed for %s", merchant.pk, w.reference)


def mark_received(ret, *, actor=None, actor_label=None):
    with transaction.atomic():
        ret = Return.objects.select_for_update().get(pk=ret.pk)
        if ret.status != RS.EXPECTED:
            return ret
        label = actor_label or (actor.get_username() if actor else "system")
        Return.objects.filter(pk=ret.pk).update(
            status=RS.RECEIVED, received_at=timezone.now(), received_by=label[:100]
        )
        record(
            "return.received",
            ret,
            before={"status": RS.EXPECTED},
            after={"status": RS.RECEIVED},
            actor=actor,
            actor_label=actor_label,
        )
    ret.refresh_from_db()
    return ret


def note_proof(ret, proof, *, actor=None):
    proof = (proof or "").strip()
    if not proof:
        raise ReturnError("Bitte den Nachweis angeben (z. B. Sendungsnummer).")
    Return.objects.filter(pk=ret.pk).update(proof=proof[:200])
    ret.proof = proof[:200]
    record("return.proof", ret, after={"proof": ret.proof}, actor=actor)
    return ret


def refund_return(ret, *, actor=None):
    """Refund exactly the lines of this return through Stripe (ADR 0022)."""
    from payments.models import Refund
    from payments.refunds import RefundError, create_refund

    ret = Return.objects.select_related("withdrawal", "order", "refund").get(pk=ret.pk)
    if ret.status == RS.REFUNDED and ret.refund and ret.refund.status != Refund.Status.FAILED:
        raise ReturnError("Diese Rücksendung ist schon erstattet.")
    if ret.status == RS.EXPECTED and not ret.proof:
        raise ReturnError("Erst erstatten, wenn die Ware erhalten ist oder ein Nachweis vorliegt.")
    items = [(rl.order_line, rl.qty) for rl in ret.lines.select_related("order_line")]
    try:
        refund = create_refund(
            ret.order, items, reason=f"Widerruf {ret.withdrawal.reference}", actor=actor
        )
    except RefundError as exc:
        raise ReturnError(str(exc)) from exc
    with transaction.atomic():
        Return.objects.filter(pk=ret.pk).update(status=RS.REFUNDED, refund=refund)
        record("return.refund", ret, after={"refund": refund.pk}, actor=actor)
        w = ret.withdrawal
        if not w.returns.exclude(status=RS.REFUNDED).exists():
            type(w).objects.filter(pk=w.pk).update(handled=True)
    return refund
