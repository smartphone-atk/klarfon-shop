import datetime as dt
from unittest import mock

import pytest
from django.utils import timezone

from orders.attention import needs_attention
from orders.models import Fulfilment
from orders.services import create_pending_order, mark_paid_and_split, transition_fulfilment
from payments.models import Refund
from payments.refunds import create_refund
from tests.test_refunds import BUYER, line, seller  # noqa: F401  (fixture)

FS = Fulfilment.Status


@pytest.fixture
def paid(two_parts):
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1), (b, 1)])
    order.billing_address = BUYER
    order.save()
    mark_paid_and_split(order, payment_intent="pi_x", shipping_address=BUYER)
    order.refresh_from_db()
    return order


def fulfilment(order, slug):
    return line(order, slug).fulfilment


def numbers(orders):
    return [order.number for order in orders]


@pytest.mark.django_db
def test_new_shipments_are_waiting_not_overdue(paid):
    found = needs_attention()
    assert len(found["awaiting"]) == 2
    assert found["overdue"] == []


@pytest.mark.django_db
def test_confirmed_but_unsent_after_the_deadline_is_overdue(paid):
    f = fulfilment(paid, "display-a")
    transition_fulfilment(f, FS.CONFIRMED)
    later = timezone.now() + dt.timedelta(hours=25)  # default deadline: 24 h
    found = needs_attention(now=later)
    assert [x.pk for x in found["overdue"]] == [f.pk]
    assert f.pk not in [x.pk for x in found["awaiting"]]


@pytest.mark.django_db
def test_rejected_shipments_wait_for_a_refund_until_refunded(seller, paid):  # noqa: F811
    f = fulfilment(paid, "akku-deckel-b")
    transition_fulfilment(f, FS.REJECTED)
    assert [x.pk for x in needs_attention()["to_refund"]] == [f.pk]
    with mock.patch(
        "payments.stripe_client.create_refund", return_value={"id": "re_1", "status": "succeeded"}
    ):
        create_refund(paid, [(line(paid, "akku-deckel-b"), 1)], reason="abgelehnt")
    assert needs_attention()["to_refund"] == []


@pytest.mark.django_db
def test_refund_problems_are_listed(paid):
    transition_fulfilment(fulfilment(paid, "akku-deckel-b"), FS.TIMED_OUT)
    pending = Refund.objects.create(order=paid, amount_cents=100, reason="x")
    failed = Refund.objects.create(order=paid, amount_cents=100, reason="x", status="failed")
    blocked = Refund.objects.create(order=paid, amount_cents=100, reason="x", status="succeeded")
    done = Refund.objects.create(
        order=paid, amount_cents=100, reason="x", status="succeeded", settled_at=timezone.now()
    )
    found = needs_attention()
    assert [r.pk for r in found["refunds_pending"]] == [pending.pk]
    assert [r.pk for r in found["refunds_failed"]] == [failed.pk]
    assert [r.pk for r in found["corrections_blocked"]] == [blocked.pk]
    assert done.pk not in [r.pk for group in found.values() for r in group]


@pytest.mark.django_db
def test_old_failed_refunds_drop_off_after_30_days(paid):
    old = Refund.objects.create(order=paid, amount_cents=100, reason="x", status="failed")
    Refund.objects.filter(pk=old.pk).update(created_at=timezone.now() - dt.timedelta(days=31))
    assert needs_attention()["refunds_failed"] == []


@pytest.mark.django_db
def test_paid_orders_without_invoice_are_listed(paid):
    assert numbers(needs_attention()["no_invoice"]) == [paid.number]


@pytest.mark.django_db
def test_admin_start_page_shows_the_counts_and_the_list_page_links(admin_client, paid):
    transition_fulfilment(fulfilment(paid, "akku-deckel-b"), FS.REJECTED)
    html = admin_client.get("/admin/").content.decode()
    assert "Offene Vorgänge" in html
    page = admin_client.get("/admin/offen/")
    assert page.status_code == 200
    body = page.content.decode()
    assert paid.number in body
    assert f"/admin/orders/order/{paid.pk}/erstatten/" in body


@pytest.mark.django_db
def test_list_page_needs_the_admin(client, paid):
    assert client.get("/admin/offen/").status_code == 302
