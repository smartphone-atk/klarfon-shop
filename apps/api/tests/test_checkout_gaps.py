import io
from unittest import mock

import pytest
import stripe
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from PIL import Image

from audit.models import AuditLog
from cart.models import Cart, CartLine
from catalog.models import PartImage
from orders.models import Order
from tests.conftest import checkout_event, make_part, signed_event
from tests.test_checkout import checkout, fill_cart
from tests.test_webhook import post_webhook


def session(sid):
    return {"id": sid, "url": f"https://checkout.stripe.com/c/pay/{sid}"}


# 1. Stripe unavailable when the customer starts the payment


@pytest.mark.django_db
def test_failed_payment_start_cancels_the_order_and_keeps_the_cart(client, two_parts):
    fill_cart(client, [{"slug": two_parts[0].slug, "qty": 2}])
    with mock.patch(
        "payments.stripe_client.create_checkout_session",
        side_effect=stripe.APIConnectionError("down"),
    ):
        assert checkout(client).status_code == 502
    order = Order.objects.get()
    assert order.status == Order.Status.CANCELLED
    assert AuditLog.objects.filter(action="order.status", object_id=str(order.pk)).exists()
    cart = Cart.objects.get()
    assert cart.order is None
    assert [line.qty for line in cart.lines.all()] == [2]

    with mock.patch(
        "payments.stripe_client.create_checkout_session", return_value=session("cs_retry")
    ):
        res = checkout(client)
    assert res.status_code == 201
    retry = Order.objects.get(number=res.json()["order_number"])
    assert retry.status == Order.Status.PENDING_PAYMENT
    assert Cart.objects.get().order == retry


# 2. An older order of the same cart is paid in another tab


@pytest.fixture
def two_attempts(client, two_parts, webhook_secret):
    """Checkout twice from the same cart: first and second pending order."""
    a, b = two_parts
    fill_cart(client, [{"slug": a.slug, "qty": 1}, {"slug": b.slug, "qty": 2}])
    with mock.patch(
        "payments.stripe_client.create_checkout_session",
        side_effect=[session("cs_first"), session("cs_second")],
    ):
        first = Order.objects.get(number=checkout(client).json()["order_number"])
        second = Order.objects.get(number=checkout(client).json()["order_number"])
    assert Cart.objects.get().order == second
    return first, second


def pay(client, order, event_id):
    payload, header = signed_event(checkout_event(event_id, order))
    assert post_webhook(client, payload, header).status_code == 200


@pytest.mark.django_db
def test_paying_the_older_order_empties_the_cart_too(client, two_attempts):
    first, _second = two_attempts
    pay(client, first, "evt_first")
    assert not CartLine.objects.exists()


@pytest.mark.django_db
def test_parts_added_after_checkout_stay_in_the_cart(client, two_attempts, merchants):
    first, _ = two_attempts
    later = make_part("spaeter-dazu", 990, merchants[0])
    fill_cart(client, [{"slug": later.slug, "qty": 1}])
    pay(client, first, "evt_first")
    assert [line.part.slug for line in CartLine.objects.all()] == ["spaeter-dazu"]


# 3. Deleting a product image removes its files


@pytest.mark.django_db
def test_deleting_an_image_removes_the_original_and_its_copies(
    merchants, settings, tmp_path, django_capture_on_commit_callbacks
):
    settings.MEDIA_ROOT = str(tmp_path)
    part = make_part("bild-loeschen", 1000, merchants[0])
    buf = io.BytesIO()
    Image.new("RGB", (1200, 900), (0, 0, 200)).save(buf, format="PNG")
    img = PartImage.objects.create(
        part=part, image=ContentFile(buf.getvalue(), name="weg.png"), alt_de="x"
    )
    names = [img.image.name, *(v["name"] for v in img.variants)]
    assert len(names) == 3 and all(storages["public"].exists(n) for n in names)
    with django_capture_on_commit_callbacks(execute=True):
        img.delete()
    assert not any(storages["public"].exists(n) for n in names)


@pytest.mark.django_db
def test_files_stay_when_the_delete_is_rolled_back(merchants, settings, tmp_path):
    from django.db import transaction

    settings.MEDIA_ROOT = str(tmp_path)
    part = make_part("bild-bleibt", 1000, merchants[0])
    buf = io.BytesIO()
    Image.new("RGB", (800, 800), (0, 0, 200)).save(buf, format="PNG")
    img = PartImage.objects.create(
        part=part, image=ContentFile(buf.getvalue(), name="bleibt.png"), alt_de="x"
    )
    try:
        with transaction.atomic():
            img.delete()
            raise RuntimeError("rollback")
    except RuntimeError:
        pass
    assert storages["public"].exists(img.image.name)
