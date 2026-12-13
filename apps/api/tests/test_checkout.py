import hashlib
from unittest import mock

import pytest

from cart.models import Cart
from orders.models import Order, ShippingPolicy
from pricing.models import PurchaseTerms


def fill_cart(client, lines):
    for line in lines:
        res = client.post("/api/v1/cart/lines/", line, content_type="application/json")
        assert res.status_code == 200, res.content


def checkout(client, email="kunde@example.com"):
    return client.post("/api/v1/checkout/", {"email": email}, content_type="application/json")


@pytest.fixture
def fake_stripe():
    session = {"id": "cs_test_abc", "url": "https://checkout.stripe.com/c/pay/cs_test_abc"}
    with mock.patch("payments.stripe_client.create_checkout_session", return_value=session) as m:
        yield m


@pytest.mark.django_db
def test_checkout_creates_pending_order_from_cart(client, two_parts, fake_stripe):
    a, b = two_parts
    fill_cart(client, [{"slug": a.slug, "qty": 2}, {"slug": b.slug, "qty": 1}])
    res = checkout(client)
    assert res.status_code == 201
    assert res.json()["checkout_url"].startswith("https://checkout.stripe.com/")

    order = Order.objects.get()
    assert order.status == "pending_payment"
    assert order.stripe_session_id == "cs_test_abc"
    assert order.gross_cents == 2 * 11900 + 2380
    assert order.net_cents + order.vat_cents == order.gross_cents
    lines = {line.title: line for line in order.lines.all()}
    assert lines["Teil display-a"].qty == 2
    assert lines["Teil display-a"].unit_gross_cents == 11900
    assert lines["Teil display-a"].offer.merchant.name == "Haendler A"
    assert Cart.objects.get().order == order


@pytest.mark.django_db
def test_checkout_snapshots_purchase_price(client, two_parts, fake_stripe):
    a, b = two_parts
    fill_cart(client, [{"slug": a.slug, "qty": 2}, {"slug": b.slug, "qty": 1}])
    checkout(client)
    lines = {line.title: line for line in Order.objects.get().lines.all()}
    # 60 % of net: 119.00 -> 100.00 net -> 60.00; 23.80 -> 20.00 net -> 12.00
    assert lines["Teil display-a"].purchase_unit_cents == 6000
    assert lines["Teil akku-deckel-b"].purchase_unit_cents == 1200
    assert lines["Teil display-a"].purchase_rule_ref.startswith("terms:")


@pytest.mark.django_db
def test_snapshots_survive_later_changes(client, two_parts, fake_stripe):
    a, _ = two_parts
    fill_cart(client, [{"slug": a.slug, "qty": 1}])
    checkout(client)
    a.sale_price_gross_cents = 99999
    a.title_de = "Neuer Titel"
    a.save()
    PurchaseTerms.objects.update(value=1000)
    line = Order.objects.get().lines.get()
    assert (line.unit_gross_cents, line.title, line.purchase_unit_cents) == (
        11900,
        "Teil display-a",
        6000,
    )


@pytest.mark.django_db
def test_checkout_passes_order_access_code_and_idempotency_key(client, two_parts, fake_stripe):
    fill_cart(client, [{"slug": two_parts[0].slug, "qty": 1}])
    checkout(client)
    order = Order.objects.get()
    kwargs = fake_stripe.call_args.kwargs
    assert kwargs["order"] == order
    assert kwargs["idempotency_key"] == f"checkout-{order.number}"
    code = kwargs["access_code"]
    assert len(code) >= 32
    assert order.access_token_hash == hashlib.sha256(code.encode()).hexdigest()
    assert code not in order.access_token_hash


@pytest.mark.django_db
def test_checkout_includes_shipping_fee(client, two_parts, fake_stripe):
    ShippingPolicy.objects.update_or_create(pk=1, defaults={"fee_cents": 495})
    fill_cart(client, [{"slug": two_parts[0].slug, "qty": 1}])
    checkout(client)
    order = Order.objects.get()
    assert order.shipping_cents == 495
    assert order.total_cents == 11900 + 495


@pytest.mark.django_db
def test_checkout_with_empty_or_missing_cart_is_rejected(client, two_parts, fake_stripe):
    assert checkout(client).status_code == 400
    assert Order.objects.count() == 0
    fake_stripe.assert_not_called()


@pytest.mark.django_db
def test_checkout_requires_a_valid_email(client, two_parts, fake_stripe):
    fill_cart(client, [{"slug": two_parts[0].slug, "qty": 1}])
    assert checkout(client, email="keine-mail").status_code == 400
    assert Order.objects.count() == 0


@pytest.mark.django_db
def test_checkout_rejects_cart_with_unavailable_line(client, two_parts, fake_stripe, merchants):
    a, b = two_parts
    fill_cart(client, [{"slug": a.slug, "qty": 1}, {"slug": b.slug, "qty": 1}])
    PurchaseTerms.objects.filter(merchant=merchants[1]).delete()
    res = checkout(client)
    assert res.status_code == 400
    assert Order.objects.count() == 0
    fake_stripe.assert_not_called()


@pytest.mark.django_db
def test_returning_from_stripe_keeps_the_cart_for_a_second_try(client, two_parts, fake_stripe):
    fill_cart(client, [{"slug": two_parts[0].slug, "qty": 1}])
    checkout(client)
    assert len(client.get("/api/v1/cart/").json()["lines"]) == 1
    fake_stripe.return_value = {"id": "cs_test_two", "url": "https://checkout.stripe.com/x"}
    assert checkout(client).status_code == 201
    assert Cart.objects.get().order.stripe_session_id == "cs_test_two"
