from unittest import mock

import pytest
import stripe
from django.core import mail

from audit.models import AuditLog
from invoicing.models import Invoice, SellerProfile
from invoicing.services import InvoiceBlocked, issue_invoice
from orders.models import Fulfilment, Order
from orders.services import create_pending_order, mark_paid_and_split, transition_fulfilment
from payments.models import Refund
from payments.refunds import RefundError, create_refund, refundable

FS = Fulfilment.Status
BUYER = {
    "name": "Erika Mustermann",
    "address": {
        "line1": "Musterweg 5",
        "line2": "",
        "postal_code": "10117",
        "city": "Berlin",
        "country": "DE",
    },
}


@pytest.fixture
def seller(db):
    return SellerProfile.objects.create(
        pk=1,
        legal_name="Klarfon GmbH (Beispiel)",
        street="Beispielstraße 1",
        postal_code="10115",
        city="Berlin",
        country="DE",
        tax_number="12/345/67890",
        email="rechnung@klarfon.example",
    )


def paid_order(two_parts, shipping_cents=0):
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 2), (b, 1)])
    order.billing_address = BUYER
    order.shipping_cents = shipping_cents
    order.save()
    mark_paid_and_split(order, payment_intent="pi_test_1", shipping_address=BUYER)
    order.refresh_from_db()
    issue_invoice(order)
    return order


@pytest.fixture
def order(seller, two_parts):
    return paid_order(two_parts)


def line(order, slug):
    return order.lines.get(part__slug=slug)


def settle(order, slug, status):
    """Move the fulfilment of a line to shipped, rejected or timed out."""
    f = line(order, slug).fulfilment
    if status == FS.SHIPPED:
        transition_fulfilment(f, FS.CONFIRMED, actor_label="merchant")
    transition_fulfilment(f, status, actor_label="merchant")


@pytest.fixture
def stripe_ok():
    with mock.patch(
        "payments.stripe_client.create_refund",
        side_effect=lambda **kw: {"id": f"re_{kw['idempotency_key']}", "status": "succeeded"},
    ) as m:
        yield m


def active_invoice(order):
    return order.invoices.filter(kind=Invoice.Kind.INVOICE, cancellations__isnull=True).get()


# --- amounts and limits ------------------------------------------------------------------


@pytest.mark.django_db
def test_everything_bought_can_be_refunded_at_first(order):
    assert refundable(order) == {line(order, "display-a").pk: 2, line(order, "akku-deckel-b").pk: 1}


@pytest.mark.django_db
def test_refund_is_the_sale_price_in_cents_and_reaches_stripe_once(order, stripe_ok, admin_user):
    settle(order, "akku-deckel-b", FS.REJECTED)
    refund = create_refund(
        order, [(line(order, "akku-deckel-b"), 1)], reason="Händler hat abgelehnt", actor=admin_user
    )
    assert refund.amount_cents == 2380
    assert refund.status == Refund.Status.SUCCEEDED
    stripe_ok.assert_called_once_with(
        payment_intent="pi_test_1",
        amount_cents=2380,
        idempotency_key=f"refund-{refund.pk}",
        metadata={"order_number": order.number, "refund": str(refund.pk)},
    )
    assert refundable(order)[line(order, "akku-deckel-b").pk] == 0


@pytest.mark.django_db
def test_part_of_a_line_can_be_refunded(order, stripe_ok):
    settle(order, "display-a", FS.SHIPPED)
    refund = create_refund(order, [(line(order, "display-a"), 1)], reason="Widerruf")
    assert refund.amount_cents == 11900
    assert refundable(order)[line(order, "display-a").pk] == 1


@pytest.mark.django_db
def test_never_more_than_was_bought(order, stripe_ok):
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    with pytest.raises(RefundError):
        create_refund(order, [(line(order, "display-a"), 3)], reason="x")
    with pytest.raises(RefundError):
        create_refund(order, [(line(order, "display-a"), 0)], reason="x")
    create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x")
    with pytest.raises(RefundError):
        create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x")
    assert stripe_ok.call_count == 1


@pytest.mark.django_db
def test_lines_still_on_their_way_cannot_be_refunded(order, stripe_ok):
    # Awaiting or confirmed: the merchant may still ship it.
    with pytest.raises(RefundError, match="noch offen"):
        create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x")
    transition_fulfilment(line(order, "akku-deckel-b").fulfilment, FS.CONFIRMED)
    with pytest.raises(RefundError, match="noch offen"):
        create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x")
    assert not stripe_ok.called


@pytest.mark.django_db
def test_a_reason_and_a_paid_order_are_required(seller, two_parts, stripe_ok):
    order = paid_order(two_parts)
    settle(order, "akku-deckel-b", FS.REJECTED)
    with pytest.raises(RefundError):
        create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="  ")
    a, _ = two_parts
    pending = create_pending_order("x@example.com", [(a, 1)])
    with pytest.raises(RefundError):
        create_refund(pending, [(pending.lines.get(), 1)], reason="x")
    assert not stripe_ok.called


@pytest.mark.django_db
def test_lines_of_another_order_are_refused(seller, two_parts, stripe_ok):
    order = paid_order(two_parts)
    other = paid_order(two_parts)
    settle(other, "akku-deckel-b", FS.REJECTED)
    with pytest.raises(RefundError):
        create_refund(order, [(line(other, "akku-deckel-b"), 1)], reason="x")


# --- Stripe outcomes ---------------------------------------------------------------------


@pytest.mark.django_db
def test_a_stripe_error_changes_nothing_but_the_failed_refund(order):
    settle(order, "akku-deckel-b", FS.REJECTED)
    with (
        mock.patch(
            "payments.stripe_client.create_refund", side_effect=stripe.StripeError("card gone")
        ),
        pytest.raises(RefundError, match="Stripe"),
    ):
        create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x")
    refund = Refund.objects.get()
    assert refund.status == Refund.Status.FAILED
    assert "card gone" in refund.error
    assert order.invoices.count() == 1
    order.refresh_from_db()
    assert order.status == Order.Status.PAID
    assert refundable(order)[line(order, "akku-deckel-b").pk] == 1  # free again
    assert mail.outbox == []


@pytest.mark.django_db
def test_a_pending_refund_blocks_the_quantity_and_waits_for_stripe(order):
    settle(order, "akku-deckel-b", FS.REJECTED)
    with mock.patch(
        "payments.stripe_client.create_refund", return_value={"id": "re_p", "status": "pending"}
    ):
        refund = create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x")
    assert refund.status == Refund.Status.PENDING
    assert refundable(order)[line(order, "akku-deckel-b").pk] == 0
    assert order.invoices.count() == 1  # nothing corrected before the money is back


# --- invoices and order state ------------------------------------------------------------


@pytest.mark.django_db
def test_partial_refund_cancels_the_invoice_and_issues_one_for_what_is_kept(order, stripe_ok):
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    original = active_invoice(order)
    create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="Händler hat abgelehnt")
    storno = order.invoices.get(kind=Invoice.Kind.CANCELLATION)
    assert storno.cancels == original
    assert storno.gross_cents == -26180
    kept = active_invoice(order)
    assert kept != original
    assert [(li["title"], li["qty"]) for li in kept.lines] == [("Teil display-a", 2)]
    assert kept.gross_cents == 23800
    order.refresh_from_db()
    assert order.status == Order.Status.COMPLETED  # the rest is shipped


@pytest.mark.django_db
def test_a_second_refund_corrects_the_newest_invoice(order, stripe_ok):
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    create_refund(order, [(line(order, "display-a"), 1)], reason="Widerruf")
    assert active_invoice(order).gross_cents == 11900 + 2380
    create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="abgelehnt")
    assert active_invoice(order).gross_cents == 11900
    assert order.invoices.filter(kind=Invoice.Kind.CANCELLATION).count() == 2


@pytest.mark.django_db
def test_refunding_everything_cancels_order_and_invoice(order, stripe_ok):
    settle(order, "display-a", FS.TIMED_OUT)
    settle(order, "akku-deckel-b", FS.REJECTED)
    create_refund(
        order,
        [(line(order, "display-a"), 2), (line(order, "akku-deckel-b"), 1)],
        reason="Keine Lieferung",
    )
    order.refresh_from_db()
    assert order.status == Order.Status.CANCELLED
    assert not order.invoices.filter(kind=Invoice.Kind.INVOICE, cancellations__isnull=True)


@pytest.mark.django_db
def test_shipping_is_refunded_with_the_last_line_or_when_asked_once(seller, two_parts, stripe_ok):
    order = paid_order(two_parts, shipping_cents=490)
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    first = create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x", shipping=True)
    assert first.amount_cents == 2380 + 490
    with pytest.raises(RefundError):
        create_refund(order, [(line(order, "display-a"), 1)], reason="x", shipping=True)
    # The kept invoice has no shipping line any more.
    assert [li["title"] for li in active_invoice(order).lines] == ["Teil display-a"]


@pytest.mark.django_db
def test_refunding_all_lines_includes_shipping(seller, two_parts, stripe_ok):
    order = paid_order(two_parts, shipping_cents=490)
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.SHIPPED)
    refund = create_refund(
        order,
        [(line(order, "display-a"), 2), (line(order, "akku-deckel-b"), 1)],
        reason="Widerruf der ganzen Bestellung",
    )
    assert refund.amount_cents == 23800 + 2380 + 490


# --- customer email and audit ------------------------------------------------------------


@pytest.mark.django_db
def test_customer_is_told_after_commit_with_the_corrected_invoices(
    order, stripe_ok, django_capture_on_commit_callbacks
):
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    with django_capture_on_commit_callbacks(execute=True):
        create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="Händler hat abgelehnt")
    (message,) = mail.outbox
    assert message.to == ["kunde@example.com"]
    assert "Erstattung" in message.subject and order.number in message.subject
    assert "23,80 €" in message.body
    assert len(message.attachments) == 2  # cancellation and new invoice


@pytest.mark.django_db
def test_every_refund_is_in_the_audit_log(order, stripe_ok, admin_user):
    settle(order, "akku-deckel-b", FS.REJECTED)
    refund = create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="x", actor=admin_user)
    entry = AuditLog.objects.get(action="refund.create")
    assert entry.actor == admin_user
    assert entry.after["amount_cents"] == 2380
    assert AuditLog.objects.filter(action="refund.status", object_id=str(refund.pk)).exists()


# --- webhook for refunds Stripe finishes later -------------------------------------------


def refund_event(event_id, refund_id, status, event_type="refund.updated"):
    return {
        "id": event_id,
        "object": "event",
        "type": event_type,
        "data": {"object": {"id": refund_id, "object": "refund", "status": status}},
    }


def post_event(client, event):
    from tests.conftest import signed_event

    payload, header = signed_event(event)
    return client.post(
        "/api/v1/stripe/webhook/",
        data=payload,
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE=header,
    )


@pytest.fixture
def pending_refund(order):
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    with mock.patch(
        "payments.stripe_client.create_refund", return_value={"id": "re_later", "status": "pending"}
    ):
        return create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="abgelehnt")


@pytest.mark.django_db
def test_webhook_finishes_a_pending_refund_once(client, webhook_secret, pending_refund):
    order = pending_refund.order
    assert post_event(client, refund_event("evt_r1", "re_later", "succeeded")).status_code == 200
    pending_refund.refresh_from_db()
    assert pending_refund.status == Refund.Status.SUCCEEDED
    assert order.invoices.filter(kind=Invoice.Kind.CANCELLATION).count() == 1
    # Stripe sends updates more than once: no second correction.
    post_event(client, refund_event("evt_r2", "re_later", "succeeded"))
    assert order.invoices.filter(kind=Invoice.Kind.CANCELLATION).count() == 1


@pytest.mark.django_db
def test_webhook_marks_a_failed_refund_and_frees_the_quantity(
    client, webhook_secret, pending_refund, settings
):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    order = pending_refund.order
    post_event(client, refund_event("evt_f1", "re_later", "failed", "refund.failed"))
    pending_refund.refresh_from_db()
    assert pending_refund.status == Refund.Status.FAILED
    assert refundable(order)[line(order, "akku-deckel-b").pk] == 1
    assert order.invoices.count() == 1


@pytest.mark.django_db
def test_webhook_ignores_refunds_it_does_not_know(client, webhook_secret, order):
    assert post_event(client, refund_event("evt_x", "re_unknown", "succeeded")).status_code == 200
    assert order.invoices.count() == 1


# --- admin page --------------------------------------------------------------------------


def refund_url(order):
    return f"/admin/orders/order/{order.pk}/erstatten/"


@pytest.mark.django_db
def test_admin_page_prefills_lines_that_never_shipped(admin_client, order):
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    res = admin_client.get(refund_url(order))
    assert res.status_code == 200
    html = res.content.decode()
    b = line(order, "akku-deckel-b")
    a = line(order, "display-a")
    assert f'name="qty-{b.pk}" value="1"' in html  # rejected: refund by default
    assert f'name="qty-{a.pk}" value="0"' in html  # shipped: only on a return


@pytest.mark.django_db
def test_admin_refund_goes_through_and_back_to_the_order(
    admin_client, admin_user, order, stripe_ok
):
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    b = line(order, "akku-deckel-b")
    a = line(order, "display-a")
    res = admin_client.post(
        refund_url(order),
        {f"qty-{b.pk}": "1", f"qty-{a.pk}": "0", "reason": "Händler hat abgelehnt"},
    )
    assert res.status_code == 302
    assert res["Location"].endswith(f"/admin/orders/order/{order.pk}/change/")
    refund = Refund.objects.get()
    assert refund.amount_cents == 2380
    assert AuditLog.objects.get(action="refund.create").actor == admin_user


@pytest.mark.django_db
def test_admin_shows_errors_and_refunds_nothing(admin_client, order, stripe_ok):
    settle(order, "akku-deckel-b", FS.REJECTED)
    b = line(order, "akku-deckel-b")
    res = admin_client.post(refund_url(order), {f"qty-{b.pk}": "5", "reason": "x"})
    assert res.status_code == 200
    assert "höchstens 1" in res.content.decode()
    res = admin_client.post(refund_url(order), {f"qty-{b.pk}": "abc", "reason": "x"})
    assert res.status_code == 200
    assert not Refund.objects.exists()
    assert not stripe_ok.called


@pytest.mark.django_db
def test_refund_page_needs_the_admin(client, order, stripe_ok):
    assert client.get(refund_url(order)).status_code == 302
    b = line(order, "akku-deckel-b")
    client.post(refund_url(order), {f"qty-{b.pk}": "1", "reason": "x"})
    assert not Refund.objects.exists()


@pytest.mark.django_db
def test_an_order_without_invoice_is_still_refunded(two_parts, stripe_ok):
    # No seller profile: the payment went through, but no invoice could be issued.
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1), (b, 1)])
    mark_paid_and_split(order, payment_intent="pi_test_2")
    settle(order, "akku-deckel-b", FS.REJECTED)
    refund = create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="abgelehnt")
    assert refund.status == Refund.Status.SUCCEEDED
    assert refund.settled_at is not None
    assert not order.invoices.exists()


@pytest.mark.django_db
def test_a_blocked_invoice_correction_alerts_the_team(order, stripe_ok, settings):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    settle(order, "akku-deckel-b", FS.REJECTED)
    with mock.patch(
        "payments.refunds.correct_invoice", side_effect=InvoiceBlocked("Verkäuferdaten fehlen")
    ):
        refund = create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="abgelehnt")
    assert refund.status == Refund.Status.SUCCEEDED  # the money is back either way
    assert refund.settled_at is None  # the correction is still open
    assert AuditLog.objects.filter(action="refund.correction_blocked").exists()


@pytest.mark.django_db
def test_the_guest_order_page_shows_what_was_refunded(client, order, stripe_ok):
    from orders.services import email_access_code

    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    code = email_access_code(order)
    body = client.get(f"/api/v1/orders/{order.number}/", {"code": code}).json()
    assert body["refunded_cents"] == 0
    first_invoice = body["invoice_number"]
    create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="abgelehnt")
    body = client.get(f"/api/v1/orders/{order.number}/", {"code": code}).json()
    assert body["refunded_cents"] == 2380
    assert body["invoice_number"] != first_invoice  # the invoice now in force
