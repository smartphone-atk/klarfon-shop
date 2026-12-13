import hashlib

import pytest

from orders.models import Fulfilment
from orders.services import create_pending_order, issue_access_code, mark_paid_and_split


@pytest.fixture
def order_with_code(two_parts):
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1), (b, 2)])
    code = issue_access_code(order)
    return order, code


def get(client, number, code=None):
    url = f"/api/v1/orders/{number}/"
    return client.get(url, {"code": code} if code is not None else {})


@pytest.mark.django_db
def test_issue_access_code_stores_only_a_hash(order_with_code):
    order, code = order_with_code
    order.refresh_from_db()
    assert order.access_token_hash == hashlib.sha256(code.encode()).hexdigest()


@pytest.mark.django_db
def test_correct_code_shows_the_order(client, order_with_code):
    order, code = order_with_code
    res = get(client, order.number, code)
    assert res.status_code == 200
    body = res.json()
    assert body["number"] == order.number
    assert body["status"] == "pending_payment"
    assert body["total_cents"] == order.total_cents
    assert sorted((line["title"], line["qty"]) for line in body["lines"]) == [
        ("Teil akku-deckel-b", 2),
        ("Teil display-a", 1),
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("code", [None, "", "falsch", "x" * 43])
def test_missing_or_wrong_code_looks_like_no_order(client, order_with_code, code):
    order, _ = order_with_code
    assert get(client, order.number, code).status_code == 404


@pytest.mark.django_db
def test_one_orders_code_never_opens_another(client, two_parts, order_with_code):
    order_a, code_a = order_with_code
    order_b = create_pending_order("b@example.com", [(two_parts[0], 1)])
    issue_access_code(order_b)
    assert get(client, order_b.number, code_a).status_code == 404
    assert get(client, "KF-GIBTESNICHT", code_a).status_code == 404


@pytest.mark.django_db
def test_order_without_code_cannot_be_opened(client, two_parts):
    order = create_pending_order("kunde@example.com", [(two_parts[0], 1)])
    assert get(client, order.number, "").status_code == 404


@pytest.mark.django_db
def test_response_contains_no_personal_or_merchant_data(client, order_with_code):
    order, code = order_with_code
    order.shipping_address = {"name": "Erika Mustermann", "address": {"city": "Berlin"}}
    order.save()
    mark_paid_and_split(order)
    text = get(client, order.number, code).content.decode()
    for secret in [
        "kunde@example.com",
        "Mustermann",
        "Berlin",
        "Haendler",
        "purchase",
        order.access_token_hash,
    ]:
        assert secret not in text


@pytest.mark.django_db
def test_shipments_show_status_and_tracking_only(client, order_with_code):
    order, code = order_with_code
    mark_paid_and_split(order)
    Fulfilment.objects.filter(order=order).update(
        status="shipped", carrier="DHL", tracking_number="00340434"
    )
    body = get(client, order.number, code).json()
    assert body["shipments"] == [
        {"status": "shipped", "carrier": "DHL", "tracking_number": "00340434"},
        {"status": "shipped", "carrier": "DHL", "tracking_number": "00340434"},
    ]
