import pytest

from cart.models import Cart, CartLine
from orders.models import Order
from orders.services import create_pending_order
from payments.models import Payment, WebhookEvent
from tests.conftest import checkout_event, signed_event


def post_webhook(client, payload, header):
    return client.post(
        "/api/v1/stripe/webhook/",
        data=payload,
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE=header,
    )


@pytest.fixture
def order(two_parts):
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1), (b, 2)])
    order.stripe_session_id = "cs_test_abc"
    order.save()
    return order


@pytest.mark.django_db
def test_bad_signature_is_rejected(client, order, webhook_secret):
    payload, header = signed_event(checkout_event("evt_1", order), secret="whsec_wrong")
    assert post_webhook(client, payload, header).status_code == 400
    order.refresh_from_db()
    assert order.status == "pending_payment"
    assert WebhookEvent.objects.count() == 0


@pytest.mark.django_db
def test_missing_signature_is_rejected(client, order, webhook_secret):
    payload, _ = signed_event(checkout_event("evt_1", order))
    assert post_webhook(client, payload, "").status_code == 400


@pytest.mark.django_db
def test_paid_event_marks_order_paid_and_splits_per_merchant(client, order, webhook_secret):
    payload, header = signed_event(checkout_event("evt_1", order))
    assert post_webhook(client, payload, header).status_code == 200
    order.refresh_from_db()
    assert order.status == "paid"
    assert order.stripe_payment_intent == "pi_test_123"
    fulfilments = list(order.fulfilments.order_by("merchant__name"))
    assert [f.merchant.name for f in fulfilments] == ["Haendler A", "Haendler B"]
    assert all(f.status == "awaiting_merchant" for f in fulfilments)
    for f in fulfilments:
        assert {line.offer.merchant_id for line in f.lines.all()} == {f.merchant_id}


@pytest.mark.django_db
def test_same_event_twice_has_one_effect(client, order, webhook_secret):
    payload, header = signed_event(checkout_event("evt_1", order))
    assert post_webhook(client, payload, header).status_code == 200
    assert post_webhook(client, payload, header).status_code == 200
    assert order.fulfilments.count() == 2
    assert WebhookEvent.objects.filter(stripe_event_id="evt_1").count() == 1


@pytest.mark.django_db
def test_second_paid_event_with_new_id_does_not_split_again(client, order, webhook_secret):
    for event_id in ("evt_1", "evt_2"):
        payload, header = signed_event(checkout_event(event_id, order))
        assert post_webhook(client, payload, header).status_code == 200
    assert order.fulfilments.count() == 2


@pytest.mark.django_db
def test_unpaid_completed_session_waits(client, order, webhook_secret):
    event = checkout_event("evt_1", order, payment_status="unpaid")
    payload, header = signed_event(event)
    assert post_webhook(client, payload, header).status_code == 200
    order.refresh_from_db()
    assert order.status == "pending_payment"
    assert order.fulfilments.count() == 0


@pytest.mark.django_db
def test_async_payment_success_marks_paid(client, order, webhook_secret):
    event = checkout_event("evt_1", order, event_type="checkout.session.async_payment_succeeded")
    payload, header = signed_event(event)
    assert post_webhook(client, payload, header).status_code == 200
    order.refresh_from_db()
    assert order.status == "paid"


@pytest.mark.django_db
def test_amount_mismatch_does_not_mark_paid(client, order, webhook_secret):
    event = checkout_event("evt_1", order, amount_total=1)
    payload, header = signed_event(event)
    assert post_webhook(client, payload, header).status_code == 200
    order.refresh_from_db()
    assert order.status == "pending_payment"
    assert order.fulfilments.count() == 0


@pytest.mark.django_db
def test_expired_session_cancels_order(client, order, webhook_secret):
    event = checkout_event(
        "evt_1", order, event_type="checkout.session.expired", payment_status="unpaid"
    )
    payload, header = signed_event(event)
    assert post_webhook(client, payload, header).status_code == 200
    order.refresh_from_db()
    assert order.status == "cancelled"


@pytest.mark.django_db
def test_unknown_event_type_is_acknowledged(client, order, webhook_secret):
    event = checkout_event("evt_1", order, event_type="customer.created")
    payload, header = signed_event(event)
    assert post_webhook(client, payload, header).status_code == 200
    assert Order.objects.get().status == "pending_payment"


@pytest.mark.django_db
def test_missing_webhook_secret_fails_loudly(client, order, settings):
    settings.STRIPE_WEBHOOK_SECRET = ""
    payload, header = signed_event(checkout_event("evt_1", order))
    assert post_webhook(client, payload, header).status_code == 500
    assert WebhookEvent.objects.count() == 0


@pytest.mark.django_db
def test_paid_event_records_one_payment(client, order, webhook_secret):
    payload, header = signed_event(checkout_event("evt_1", order))
    post_webhook(client, payload, header)
    post_webhook(client, payload, header)
    payload2, header2 = signed_event(checkout_event("evt_2", order))
    post_webhook(client, payload2, header2)
    payment = Payment.objects.get()
    assert payment.order == order
    assert payment.stripe_payment_intent == "pi_test_123"
    assert payment.amount_cents == order.total_cents
    assert payment.status == "succeeded"


@pytest.mark.django_db
def test_paid_event_empties_the_cart_that_placed_the_order(client, order, webhook_secret):
    cart = Cart.objects.create(token_hash="h" * 64, order=order)
    CartLine.objects.create(cart=cart, part=order.lines.first().part, qty=1)
    payload, header = signed_event(checkout_event("evt_1", order))
    post_webhook(client, payload, header)
    assert not CartLine.objects.filter(cart=cart).exists()


@pytest.mark.django_db
def test_amount_check_includes_shipping(client, order, webhook_secret):
    order.shipping_cents = 495
    order.save()
    short = checkout_event("evt_1", order, amount_total=order.gross_cents)
    payload, header = signed_event(short)
    post_webhook(client, payload, header)
    order.refresh_from_db()
    assert order.status == "pending_payment"
    full = checkout_event("evt_2", order, amount_total=order.gross_cents + 495)
    payload, header = signed_event(full)
    post_webhook(client, payload, header)
    order.refresh_from_db()
    assert order.status == "paid"
