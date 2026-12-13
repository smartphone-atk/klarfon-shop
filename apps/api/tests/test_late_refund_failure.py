"""A refund Stripe reports as failed after it had succeeded (ADR 0026)."""

import datetime as dt
from unittest import mock

import pytest
from django.core import mail
from django.utils import timezone

from audit.models import AuditLog
from invoicing.models import Invoice
from merchants.statement import build_statement
from orders.models import Fulfilment, Order
from payments.models import Refund
from payments.refunds import RefundError, create_refund, record_manual_refund, refundable
from tests.test_refunds import (  # noqa: F401  (fixtures)
    line,
    order,
    post_event,
    refund_event,
    seller,
    settle,
    stripe_ok,
)

FS = Fulfilment.Status


@pytest.fixture
def returned(order, stripe_ok, settings):  # noqa: F811
    """The display (2 × 119,00 €) shipped, came back and was refunded through Stripe."""
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.SHIPPED)
    refund = create_refund(order, [(line(order, "display-a"), 2)], reason="Rücksendung")
    assert refund.status == Refund.Status.SUCCEEDED and refund.settled_at
    mail.outbox.clear()
    return refund


def fail_later(client, refund, reason="expired_or_canceled_card", event_id="evt_late"):
    obj_event = refund_event(event_id, refund.stripe_refund_id, "failed", "refund.failed")
    obj_event["data"]["object"]["failure_reason"] = reason
    return post_event(client, obj_event)


@pytest.mark.django_db
def test_a_late_failure_keeps_the_paperwork_and_asks_for_a_manual_refund(
    client, webhook_secret, returned, django_capture_on_commit_callbacks
):
    o = returned.order
    invoices_before = o.invoices.count()
    with django_capture_on_commit_callbacks(execute=True):
        assert fail_later(client, returned).status_code == 200
    returned.refresh_from_db()
    o.refresh_from_db()
    assert returned.status == Refund.Status.MANUAL_DUE
    assert returned.failure_reason == "expired_or_canceled_card"
    # The cancellation and the new invoice stay: the customer is still owed the money.
    assert o.invoices.count() == invoices_before
    assert o.status == Order.Status.COMPLETED
    # The lines cannot go to Stripe a second time.
    assert refundable(o)[line(o, "display-a").pk] == 0
    subjects = [m.subject for m in mail.outbox]
    assert any("manuell erstatten" in s for s in subjects)  # team
    customer = [m for m in mail.outbox if m.to == ["kunde@example.com"]]
    assert len(customer) == 1
    assert "fehlgeschlagen" in customer[0].body and "238,00 €" in customer[0].body
    assert AuditLog.objects.filter(action="refund.status", object_id=str(returned.pk)).exists()


@pytest.mark.django_db
def test_the_customer_is_told_only_once(
    client, webhook_secret, returned, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        fail_later(client, returned, event_id="evt_a")
        fail_later(client, returned, event_id="evt_b")
        post_event(client, refund_event("evt_c", returned.stripe_refund_id, "canceled"))
    assert len([m for m in mail.outbox if m.to == ["kunde@example.com"]]) == 1


@pytest.mark.django_db
def test_a_later_succeeded_update_does_not_undo_it(client, webhook_secret, returned):
    fail_later(client, returned)
    post_event(client, refund_event("evt_old", returned.stripe_refund_id, "succeeded"))
    returned.refresh_from_db()
    assert returned.status == Refund.Status.MANUAL_DUE


@pytest.mark.django_db
def test_a_failure_before_settlement_stays_a_plain_failure(client, webhook_secret, order):  # noqa: F811
    settle(order, "akku-deckel-b", FS.REJECTED)
    with mock.patch(
        "payments.stripe_client.create_refund", return_value={"id": "re_p", "status": "pending"}
    ):
        refund = create_refund(order, [(line(order, "akku-deckel-b"), 1)], reason="abgelehnt")
    fail_later(client, refund)
    refund.refresh_from_db()
    assert refund.status == Refund.Status.FAILED
    assert refundable(order)[line(order, "akku-deckel-b").pk] == 1


@pytest.mark.django_db
def test_recording_the_manual_refund(client, webhook_secret, returned, admin_user):
    fail_later(client, returned)
    returned.refresh_from_db()
    record_manual_refund(
        returned,
        paid_on=dt.date(2026, 11, 4),
        method="Überweisung",
        reference="DE12 … / Verwendungszweck KF",
        actor=admin_user,
    )
    returned.refresh_from_db()
    assert returned.status == Refund.Status.MANUAL
    assert returned.manual_paid_on == dt.date(2026, 11, 4)
    assert AuditLog.objects.filter(action="refund.manual").count() == 1
    with pytest.raises(RefundError, match="nicht"):
        record_manual_refund(returned, paid_on=dt.date(2026, 11, 5), method="x", reference="y")


@pytest.mark.django_db
def test_only_a_due_refund_can_be_recorded_as_manual(returned):
    with pytest.raises(RefundError, match="nicht"):
        record_manual_refund(returned, paid_on=dt.date(2026, 11, 4), method="x", reference="y")


@pytest.mark.django_db
def test_a_later_refund_keeps_counting_the_manual_one(client, webhook_secret, returned, stripe_ok):  # noqa: F811
    o = returned.order
    fail_later(client, returned)
    create_refund(o, [(line(o, "akku-deckel-b"), 1)], reason="Rücksendung")
    # Nothing kept: the display is owed back by hand, the cover went back through Stripe.
    newest = o.invoices.order_by("-pk").first()
    assert newest.kind == Invoice.Kind.CANCELLATION
    o.refresh_from_db()
    assert o.status == Order.Status.COMPLETED  # all shipped; nothing cancelled after shipping


@pytest.mark.django_db
def test_order_page_and_merchant_statement_still_count_it(client, webhook_secret, returned):
    from orders.serializers import GuestOrderSerializer

    o = returned.order
    fail_later(client, returned)
    assert GuestOrderSerializer(o).data["refunded_cents"] == 23800
    now = timezone.localtime()
    merchant = line(o, "display-a").fulfilment.merchant
    kinds = [r.kind for r in build_statement(merchant, now.year, now.month).rows]
    assert "Rücksendung" in kinds


@pytest.mark.django_db
def test_admin_records_the_manual_refund(admin_client, client, webhook_secret, returned):
    fail_later(client, returned)
    url = f"/admin/payments/refund/{returned.pk}/manuell/"
    page = admin_client.get(url)
    assert page.status_code == 200
    assert "expired_or_canceled_card" in page.content.decode()
    res = admin_client.post(
        url, {"paid_on": "2026-11-04", "method": "Überweisung", "reference": "Ref 1"}
    )
    assert res.status_code == 302
    returned.refresh_from_db()
    assert returned.status == Refund.Status.MANUAL


@pytest.mark.django_db
def test_manual_page_needs_the_admin(client, returned):
    assert client.get(f"/admin/payments/refund/{returned.pk}/manuell/").status_code == 302
