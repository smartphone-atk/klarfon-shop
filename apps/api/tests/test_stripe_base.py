import pytest
from django.core.exceptions import ImproperlyConfigured

from payments import stripe_client


def test_stripe_api_base_points_the_client_at_a_stand_in(settings):
    settings.STRIPE_SECRET_KEY = "sk_test_e2e"
    settings.STRIPE_API_BASE = "http://stripe-fake:12111"
    client = stripe_client._client()
    assert client._requestor.base_addresses["api"] == "http://stripe-fake:12111"


def test_stripe_api_base_is_refused_with_a_live_key(settings):
    settings.STRIPE_SECRET_KEY = "sk_live_" + "x" * 8
    settings.STRIPE_API_BASE = "http://stripe-fake:12111"
    with pytest.raises(ImproperlyConfigured):
        stripe_client._client()


def test_without_override_the_real_stripe_api_is_used(settings):
    settings.STRIPE_SECRET_KEY = "sk_test_e2e"
    settings.STRIPE_API_BASE = ""
    assert stripe_client._client()._requestor.base_addresses["api"] == "https://api.stripe.com"
