import hashlib

import pytest

from cart.models import Cart
from cart.services import CART_COOKIE
from orders.models import ShippingPolicy
from pricing.models import PurchaseTerms
from tests.conftest import make_part


def add(client, slug, qty=1):
    return client.post(
        "/api/v1/cart/lines/", {"slug": slug, "qty": qty}, content_type="application/json"
    )


def set_qty(client, slug, qty):
    return client.patch(
        f"/api/v1/cart/lines/{slug}/", {"qty": qty}, content_type="application/json"
    )


@pytest.mark.django_db
def test_empty_cart_without_cookie_creates_nothing(client):
    body = client.get("/api/v1/cart/").json()
    assert body["lines"] == []
    assert body["total_cents"] == 0
    assert body["checkout_ready"] is False
    assert Cart.objects.count() == 0
    assert CART_COOKIE not in client.cookies


@pytest.mark.django_db
def test_adding_a_line_creates_a_cart_with_a_hashed_token(client, two_parts):
    a, _ = two_parts
    res = add(client, a.slug, 2)
    assert res.status_code == 200
    token = client.cookies[CART_COOKIE].value
    morsel = client.cookies[CART_COOKIE]
    assert morsel["httponly"] and morsel["samesite"] == "Lax"
    cart = Cart.objects.get()
    assert cart.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in cart.token_hash
    body = res.json()
    assert [(line["slug"], line["qty"]) for line in body["lines"]] == [(a.slug, 2)]
    assert body["items_gross_cents"] == 2 * 11900


@pytest.mark.django_db
def test_adding_the_same_part_again_increments(client, two_parts):
    a, _ = two_parts
    add(client, a.slug, 1)
    body = add(client, a.slug, 2).json()
    assert body["lines"][0]["qty"] == 3
    assert Cart.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("qty", [0, -1, 21])
def test_invalid_quantities_are_rejected(client, two_parts, qty):
    assert add(client, two_parts[0].slug, qty).status_code == 400


@pytest.mark.django_db
def test_quantity_above_stock_is_rejected(client, two_parts):
    assert add(client, two_parts[0].slug, 6).status_code == 400  # stock is 5


@pytest.mark.django_db
def test_unknown_or_unsellable_parts_cannot_be_added(client, merchants):
    assert add(client, "gibt-es-nicht").status_code == 400
    p = make_part("ohne-konditionen", 1000, merchants[0])
    PurchaseTerms.objects.filter(merchant=merchants[0]).delete()
    assert add(client, p.slug).status_code == 400


@pytest.mark.django_db
def test_set_and_remove_lines(client, two_parts):
    a, b = two_parts
    add(client, a.slug)
    add(client, b.slug)
    body = set_qty(client, a.slug, 4).json()
    assert {line["slug"]: line["qty"] for line in body["lines"]} == {a.slug: 4, b.slug: 1}
    body = client.delete(f"/api/v1/cart/lines/{b.slug}/").json()
    assert [line["slug"] for line in body["lines"]] == [a.slug]


@pytest.mark.django_db
def test_line_that_stops_being_sellable_is_flagged(client, two_parts, merchants):
    a, b = two_parts
    add(client, a.slug)
    add(client, b.slug)
    PurchaseTerms.objects.filter(merchant=merchants[1]).delete()  # b becomes unsellable
    body = client.get("/api/v1/cart/").json()
    flags = {line["slug"]: line["available"] for line in body["lines"]}
    assert flags == {a.slug: True, b.slug: False}
    assert body["checkout_ready"] is False
    assert body["items_gross_cents"] == 11900  # unavailable lines are not charged


@pytest.mark.django_db
def test_carts_are_isolated_between_cookies(client, two_parts):
    from django.test import Client

    add(client, two_parts[0].slug)
    other = Client()
    assert other.get("/api/v1/cart/").json()["lines"] == []
    other.cookies[CART_COOKIE] = "forged-or-stale-token"
    assert other.get("/api/v1/cart/").json()["lines"] == []
    add(other, two_parts[1].slug)
    assert Cart.objects.count() == 2
    assert [line["slug"] for line in client.get("/api/v1/cart/").json()["lines"]] == [
        two_parts[0].slug
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "fee,free_from,expected",
    [(0, None, 0), (495, None, 495), (495, 5000, 0), (495, 30000, 495)],
)
def test_shipping_policy_applies_to_cart_totals(client, two_parts, fee, free_from, expected):
    ShippingPolicy.objects.update_or_create(
        pk=1, defaults={"fee_cents": fee, "free_from_cents": free_from}
    )
    body = add(client, two_parts[0].slug).json()  # 119.00
    assert body["shipping_cents"] == expected
    assert body["total_cents"] == 11900 + expected


@pytest.mark.django_db
def test_default_shipping_is_free(client, two_parts):
    assert add(client, two_parts[0].slug).json()["shipping_cents"] == 0
