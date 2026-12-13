import datetime as dt
from io import StringIO

import pytest
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.utils import timezone

from audit.models import AuditLog
from cart.models import Cart, CartLine
from orders.models import Fulfilment, Order
from orders.services import create_pending_order, mark_paid_and_split

NOW = timezone.now()


def ago(days):
    return NOW - dt.timedelta(days=days)


def cart(created_days_ago, part):
    c = Cart.objects.create(token_hash=f"{created_days_ago:064d}")
    Cart.objects.filter(pk=c.pk).update(created_at=ago(created_days_ago))
    CartLine.objects.create(cart=c, part=part, qty=1)
    return c


@pytest.fixture
def paid_order(two_parts):
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1), (b, 1)])
    mark_paid_and_split(order, payment_intent="pi_1", shipping_address=None, actor_label="t")
    return order


def purge(*args):
    out = StringIO()
    call_command("purge_old_data", *args, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_carts_older_than_the_cookie_are_deleted(two_parts):
    old, young = cart(32, two_parts[0]), cart(20, two_parts[0])
    purge()
    assert list(Cart.objects.all()) == [young]
    assert not CartLine.objects.filter(cart_id=old.pk).exists()


@pytest.mark.django_db
def test_expired_merchant_links_are_forgotten_after_90_days(paid_order):
    f_old, f_recent = paid_order.fulfilments.order_by("pk")
    Fulfilment.objects.filter(pk=f_old.pk).update(
        access_token_hash="a" * 64, link_expires_at=ago(91)
    )
    Fulfilment.objects.filter(pk=f_recent.pk).update(
        access_token_hash="b" * 64, link_expires_at=ago(10)
    )
    purge()
    f_old.refresh_from_db()
    f_recent.refresh_from_db()
    assert f_old.access_token_hash == "" and f_old.status == "awaiting_merchant"
    assert f_recent.access_token_hash == "b" * 64


@pytest.mark.django_db
def test_expired_admin_sessions_are_removed(db):
    Session.objects.create(session_key="alt", session_data="x", expire_date=ago(1))
    Session.objects.create(session_key="neu", session_data="x", expire_date=ago(-1))
    purge()
    assert list(Session.objects.values_list("session_key", flat=True)) == ["neu"]


@pytest.mark.django_db
def test_dry_run_counts_without_deleting(two_parts):
    cart(40, two_parts[0])
    out = purge("--dry-run")
    assert "carts: 1" in out
    assert Cart.objects.count() == 1


@pytest.mark.django_db
def test_orders_invoices_audit_and_withdrawals_are_never_touched(paid_order, two_parts):
    Order.objects.filter(pk=paid_order.pk).update(created_at=ago(4000))
    Fulfilment.objects.filter(order=paid_order).update(link_expires_at=ago(4000))
    from withdrawals.models import WithdrawalRequest

    counts = lambda: (  # noqa: E731
        Order.objects.count(),
        Fulfilment.objects.count(),
        AuditLog.objects.count(),
        WithdrawalRequest.objects.count(),
    )
    before = counts()
    purge()
    assert counts() == before
