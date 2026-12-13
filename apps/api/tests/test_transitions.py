import pytest

from orders.models import Fulfilment, Order
from orders.services import InvalidTransition, transition_fulfilment, transition_order

ORDER_ALLOWED = {
    ("pending_payment", "paid"),
    ("pending_payment", "cancelled"),
    ("paid", "completed"),
    ("paid", "cancelled"),
}
FULFILMENT_ALLOWED = {
    ("awaiting_merchant", "confirmed"),
    ("awaiting_merchant", "rejected"),
    ("awaiting_merchant", "timed_out"),
    ("confirmed", "shipped"),
    ("confirmed", "rejected"),
}


@pytest.mark.django_db
@pytest.mark.parametrize("src", Order.Status.values)
@pytest.mark.parametrize("dst", Order.Status.values)
def test_order_transitions(src, dst):
    order = Order.objects.create(email="k@example.com", status=src)
    if (src, dst) in ORDER_ALLOWED:
        transition_order(order, dst)
        order.refresh_from_db()
        assert order.status == dst
    else:
        with pytest.raises(InvalidTransition):
            transition_order(order, dst)
        order.refresh_from_db()
        assert order.status == src


@pytest.mark.django_db
@pytest.mark.parametrize("src", Fulfilment.Status.values)
@pytest.mark.parametrize("dst", Fulfilment.Status.values)
def test_fulfilment_transitions(src, dst, merchants):
    order = Order.objects.create(email="k@example.com", status="paid")
    f = Fulfilment.objects.create(order=order, merchant=merchants[0], status=src)
    if (src, dst) in FULFILMENT_ALLOWED:
        transition_fulfilment(f, dst)
        f.refresh_from_db()
        assert f.status == dst
    else:
        with pytest.raises(InvalidTransition):
            transition_fulfilment(f, dst)
        f.refresh_from_db()
        assert f.status == src


@pytest.mark.django_db
def test_order_completes_when_last_fulfilment_ships(merchants):
    order = Order.objects.create(email="k@example.com", status="paid")
    f1 = Fulfilment.objects.create(order=order, merchant=merchants[0], status="confirmed")
    f2 = Fulfilment.objects.create(order=order, merchant=merchants[1], status="confirmed")
    transition_fulfilment(f1, "shipped")
    order.refresh_from_db()
    assert order.status == "paid"
    transition_fulfilment(f2, "shipped")
    order.refresh_from_db()
    assert order.status == "completed"
