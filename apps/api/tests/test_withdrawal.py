import pytest
from django.core import mail
from django.core.cache import cache

from orders.services import create_pending_order, mark_paid_and_split
from withdrawals.models import WithdrawalRequest


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()


def declare(client, **data):
    body = {
        "name": "Erika Mustermann",
        "email": "kunde@example.com",
        "order_number": "",
        "message": "",
        **data,
    }
    return client.post("/api/v1/widerruf/", body, content_type="application/json")


@pytest.mark.django_db
def test_withdrawal_is_recorded_confirmed_and_reported(
    client, two_parts, settings, django_capture_on_commit_callbacks
):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    order = create_pending_order("Kunde@Example.com", [(two_parts[0], 1)])
    mark_paid_and_split(order)
    with django_capture_on_commit_callbacks(execute=True):
        res = declare(client, order_number=order.number, message="Passt nicht")
    assert res.status_code == 201
    req = WithdrawalRequest.objects.get()
    assert req.order == order  # number and email match (case-insensitive)
    body = res.json()
    assert body["reference"] == req.reference
    confirm = next(m for m in mail.outbox if m.to == ["kunde@example.com"])
    assert "Eingangsbestätigung" in confirm.subject
    assert order.number in confirm.body and req.reference in confirm.body
    assert "Passt nicht" in confirm.body
    assert any(m.to == ["team@klarfon.example"] for m in mail.outbox)


@pytest.mark.django_db
def test_unknown_order_is_still_recorded_and_confirmed(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        res = declare(client, order_number="KF-UNBEKANNT")
    assert res.status_code == 201
    assert WithdrawalRequest.objects.get().order is None
    assert any(m.to == ["kunde@example.com"] for m in mail.outbox)


@pytest.mark.django_db
def test_email_must_match_to_link_an_order(client, two_parts):
    order = create_pending_order("echt@example.com", [(two_parts[0], 1)])
    declare(client, order_number=order.number, email="fremd@example.com")
    assert WithdrawalRequest.objects.get().order is None


@pytest.mark.django_db
@pytest.mark.parametrize("data", [{"email": "keine-mail"}, {"name": ""}, {"email": ""}])
def test_invalid_declarations_are_rejected(client, data):
    assert declare(client, **data).status_code == 400
    assert WithdrawalRequest.objects.count() == 0


@pytest.mark.django_db
def test_declarations_are_rate_limited(client, settings):
    settings.WITHDRAWAL_RATE = (3, 60)
    codes = [declare(client).status_code for _ in range(5)]
    assert codes == [201, 201, 201, 429, 429]
