import datetime as dt
import hashlib
import hmac
import json
import time

import pytest
from django.test import override_settings

from catalog.models import Merchant, Offer, Part
from pricing.models import PurchaseTerms

WEBHOOK_SECRET = "whsec_test_secret"


LONG_AGO = dt.date(2020, 1, 1)


def default_terms(merchant, percent_bp=6000):
    """Merchant default: purchase price = percent of the net sale price."""
    return PurchaseTerms.objects.create(
        merchant=merchant, kind=PurchaseTerms.Kind.PERCENT, value=percent_bp, valid_from=LONG_AGO
    )


@pytest.fixture
def merchants(db):
    a = Merchant.objects.create(name="Haendler A", contact_email="a@example.com")
    b = Merchant.objects.create(name="Haendler B", contact_email="b@example.com")
    default_terms(a)
    default_terms(b)
    return a, b


def make_part(slug, gross_cents, merchant, stock=5, priority=0):
    part = Part.objects.create(
        slug=slug,
        title_de=f"Teil {slug}",
        part_type="display",
        sale_price_gross_cents=gross_cents,
        vat_rate_bp=1900,
    )
    Offer.objects.create(
        part=part,
        merchant=merchant,
        merchant_sku=f"SKU-{slug}",
        stock_qty=stock,
        condition="aftermarket",
        quality_grade=4,
        priority=priority,
    )
    return part


@pytest.fixture
def two_parts(merchants):
    a, b = merchants
    return make_part("display-a", 11900, a), make_part("akku-deckel-b", 2380, b)


@pytest.fixture
def webhook_secret():
    with override_settings(STRIPE_WEBHOOK_SECRET=WEBHOOK_SECRET):
        yield WEBHOOK_SECRET


def signed_event(event, secret=WEBHOOK_SECRET, timestamp=None):
    """Build a payload and a Stripe-Signature header the way Stripe does."""
    payload = json.dumps(event)
    ts = int(timestamp or time.time())
    signature = hmac.new(secret.encode(), f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest()
    return payload, f"t={ts},v1={signature}"


def checkout_event(
    event_id,
    order,
    event_type="checkout.session.completed",
    payment_status="paid",
    amount_total=None,
):
    return {
        "id": event_id,
        "object": "event",
        "type": event_type,
        "data": {
            "object": {
                "id": order.stripe_session_id,
                "object": "checkout.session",
                "payment_status": payment_status,
                "amount_total": order.gross_cents if amount_total is None else amount_total,
                "currency": "eur",
                "payment_intent": "pi_test_123",
                "metadata": {"order_number": order.number},
            }
        },
    }
