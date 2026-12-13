"""Product data for the Merchant API v1 (products_v1, accounts.productInputs).

Field names and enums checked against developers.google.com/merchant/api/reference
on 2026-10-28: ProductInput.offerId/contentLanguage/feedLabel/productAttributes;
Price.amountMicros (string) and currencyCode; Availability IN_STOCK; Condition
NEW/USED/REFURBISHED; Shipping.country/price.
"""

import base64

from django.conf import settings

from orders.models import ShippingPolicy
from pricing.services import select_offer

CONTENT_LANGUAGE = "de"
FEED_LABEL = "DE"
CONDITIONS = {"original": "NEW", "aftermarket": "NEW", "refurbished": "REFURBISHED"}


def _price(cents):
    return {"amountMicros": str(cents * 10_000), "currencyCode": "EUR"}


def product_input_name(offer_id):
    raw = f"{CONTENT_LANGUAGE}~{FEED_LABEL}~{offer_id}".encode()
    encoded = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"accounts/{settings.MERCHANT_ACCOUNT_ID}/productInputs/{encoded}"


def build_product_input(part):
    """The ProductInput for one sellable part with at least one image."""
    from catalog.gtin import is_valid_gtin

    offer, _purchase = select_offer(part, 1)
    images = [img.image.url for img in part.images.all()]
    storefront = settings.STOREFRONT_URL.rstrip("/")
    policy = ShippingPolicy.current()
    attrs = {
        "title": part.title_de[:150],
        "description": (part.description_de or part.title_de)[:5000],
        "link": f"{storefront}/teile/{part.slug}",
        "imageLink": images[0],
        "price": _price(part.sale_price_gross_cents),  # gross, as required for Germany
        "availability": "IN_STOCK",
        "condition": CONDITIONS[offer.condition],
        "shipping": [
            {"country": "DE", "price": _price(policy.shipping_for(part.sale_price_gross_cents))}
        ],
    }
    if len(images) > 1:
        attrs["additionalImageLinks"] = images[1:11]
    if is_valid_gtin(part.ean):
        attrs["gtins"] = [part.ean]
    else:
        # No GTIN and no reliable brand + MPN: say so instead of guessing.
        attrs["identifierExists"] = False
    return {
        "offerId": part.slug,
        "contentLanguage": CONTENT_LANGUAGE,
        "feedLabel": FEED_LABEL,
        "productAttributes": attrs,
    }
