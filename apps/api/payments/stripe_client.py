"""The only module that talks to the Stripe API."""

import stripe
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _client():
    base = settings.STRIPE_API_BASE
    if not base:
        return stripe.StripeClient(settings.STRIPE_SECRET_KEY)
    # Only for the end-to-end tests (e2e/): a local stand-in instead of Stripe.
    if not settings.STRIPE_SECRET_KEY.startswith("sk_test_"):
        raise ImproperlyConfigured("STRIPE_API_BASE is only allowed with a test key.")
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY, base_addresses={"api": base})


def create_checkout_session(*, order, idempotency_key, access_code):
    base = settings.STOREFRONT_URL.rstrip("/")
    params = {
        "mode": "payment",
        "customer_email": order.email,
        "locale": "de",
        "line_items": [
            {
                "quantity": line.qty,
                "price_data": {
                    "currency": "eur",
                    "unit_amount": line.unit_gross_cents,
                    "product_data": {"name": line.title},
                },
            }
            for line in order.lines.all()
        ],
        "shipping_address_collection": {"allowed_countries": ["DE"]},
        # An invoice needs the buyer's name and address.
        "billing_address_collection": "required",
        "metadata": {"order_number": order.number},
        "payment_intent_data": {"metadata": {"order_number": order.number}},
        # The guest order page; the code is the customer's key to it.
        "success_url": f"{base}/bestellung/{order.number}?code={access_code}",
        "cancel_url": f"{base}/warenkorb",
    }
    if order.shipping_cents:
        params["shipping_options"] = [
            {
                "shipping_rate_data": {
                    "type": "fixed_amount",
                    "display_name": "Versand",
                    "fixed_amount": {"amount": order.shipping_cents, "currency": "eur"},
                }
            }
        ]
    session = _client().v1.checkout.sessions.create(
        params=params, options={"idempotency_key": idempotency_key}
    )
    return {"id": session.id, "url": session.url}


def verify_event(payload, sig_header):
    """Raise stripe.SignatureVerificationError or ValueError when invalid."""
    return stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)


def create_refund(*, payment_intent, amount_cents, idempotency_key, metadata):
    """Refund part of a payment. The idempotency key makes a retry refund only once."""
    refund = _client().v1.refunds.create(
        params={"payment_intent": payment_intent, "amount": amount_cents, "metadata": metadata},
        options={"idempotency_key": idempotency_key},
    )
    return {"id": refund.id, "status": refund.status}
