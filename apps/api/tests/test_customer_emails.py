import pytest
from django.core import mail

from invoicing.models import SellerProfile
from notifications.services import order_link, send_order_confirmation, send_shipment_notice
from orders.models import Fulfilment
from orders.services import create_pending_order, find_order_by_code, mark_paid_and_split
from tests.conftest import checkout_event, signed_event

ADDRESS = {
    "name": "Erika Mustermann",
    "address": {
        "line1": "Musterweg 5",
        "line2": "",
        "postal_code": "10117",
        "city": "Berlin",
        "country": "DE",
    },
}


@pytest.fixture
def seller(db):
    return SellerProfile.objects.create(
        pk=1,
        legal_name="Klarfon GmbH (Beispiel)",
        street="Beispielstraße 1",
        postal_code="10115",
        city="Berlin",
        country="DE",
        tax_number="12/345/67890",
    )


@pytest.fixture
def paid_via_webhook(client, two_parts, seller, webhook_secret, django_capture_on_commit_callbacks):
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1), (b, 1)])
    order.stripe_session_id = "cs_test_abc"
    order.save()
    event = checkout_event("evt_1", order)
    event["data"]["object"]["collected_information"] = {"shipping_details": ADDRESS}
    event["data"]["object"]["customer_details"] = {
        "name": "Erika Mustermann",
        "email": "kunde@example.com",
        "address": ADDRESS["address"],
    }
    payload, header = signed_event(event)
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            "/api/v1/stripe/webhook/",
            data=payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=header,
        )
    order.refresh_from_db()
    return order


def customer_mails():
    return [m for m in mail.outbox if m.to == ["kunde@example.com"]]


@pytest.mark.django_db
def test_paid_order_gets_one_styled_confirmation_with_invoice(paid_via_webhook):
    (msg,) = customer_mails()
    assert paid_via_webhook.number in msg.subject
    html, mimetype = msg.alternatives[0]
    assert mimetype == "text/html"
    assert "<table" in html and "Teil display-a" in html
    assert "Teil display-a" in msg.body  # plain-text part too
    (name, content, ctype) = msg.attachments[0]
    invoice = paid_via_webhook.invoices.get(kind="invoice")
    assert name == f"Rechnung-{invoice.number}.pdf"
    assert ctype == "application/pdf" and content.startswith(b"%PDF")


@pytest.mark.django_db
def test_billing_address_is_taken_from_stripe(paid_via_webhook):
    assert paid_via_webhook.billing_address["name"] == "Erika Mustermann"
    assert paid_via_webhook.invoices.get().buyer["address"]["city"] == "Berlin"


@pytest.mark.django_db
def test_email_link_opens_the_order_page(client, paid_via_webhook):
    link = order_link(paid_via_webhook)
    assert link in customer_mails()[0].body
    code = link.split("code=")[1]
    assert find_order_by_code(paid_via_webhook.number, code) == paid_via_webhook
    assert find_order_by_code(paid_via_webhook.number, code[:-1] + "x") is None


@pytest.mark.django_db
def test_repeated_paid_events_send_one_confirmation(
    client, paid_via_webhook, webhook_secret, django_capture_on_commit_callbacks
):
    payload, header = signed_event(checkout_event("evt_2", paid_via_webhook))
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            "/api/v1/stripe/webhook/",
            data=payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=header,
        )
    assert len(customer_mails()) == 1


@pytest.mark.django_db
def test_missing_seller_profile_still_confirms_and_alerts_team(
    client, two_parts, webhook_secret, django_capture_on_commit_callbacks, settings
):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    order = create_pending_order("kunde@example.com", [(two_parts[0], 1)])
    order.stripe_session_id = "cs_test_abc"
    order.save()
    payload, header = signed_event(checkout_event("evt_1", order))
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            "/api/v1/stripe/webhook/",
            data=payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=header,
        )
    (msg,) = customer_mails()
    assert msg.attachments == []
    assert any(m.to == ["team@klarfon.example"] and "Rechnung" in m.subject for m in mail.outbox)


@pytest.mark.django_db
def test_shipment_notice_has_tracking_and_link(
    seller, two_parts, django_capture_on_commit_callbacks
):
    order = create_pending_order("kunde@example.com", [(two_parts[0], 1), (two_parts[1], 1)])
    mark_paid_and_split(order, shipping_address=ADDRESS)
    f = order.fulfilments.order_by("pk").first()
    Fulfilment.objects.filter(pk=f.pk).update(
        status="shipped", carrier="DHL", tracking_number="00340434"
    )
    f.refresh_from_db()
    with django_capture_on_commit_callbacks(execute=True):
        send_shipment_notice(f)
    (msg,) = customer_mails()
    assert "00340434" in msg.body and "DHL" in msg.body
    assert "1 von 2" in msg.subject or "1 von 2" in msg.body
    assert order_link(order) in msg.body
    assert msg.alternatives[0][1] == "text/html"


@pytest.mark.django_db
def test_merchant_ship_action_notifies_the_customer(
    client, seller, two_parts, django_capture_on_commit_callbacks
):
    import re

    from merchants.services import notify_new_fulfilments

    order = create_pending_order("kunde@example.com", [(two_parts[0], 1)])
    with django_capture_on_commit_callbacks(execute=True):
        mark_paid_and_split(order, shipping_address=ADDRESS)
        notify_new_fulfilments(order)
    token = re.search(r"/haendler/auftrag/([A-Za-z0-9_-]{40,})/", mail.outbox[-1].body).group(1)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            f"/haendler/auftrag/{token}/",
            {"action": "ship", "carrier": "DHL", "tracking_number": "777"},
        )
    assert any("777" in m.body for m in customer_mails())


@pytest.mark.django_db
def test_send_order_confirmation_is_idempotent(
    seller, two_parts, django_capture_on_commit_callbacks
):
    order = create_pending_order("kunde@example.com", [(two_parts[0], 1)])
    mark_paid_and_split(order)
    with django_capture_on_commit_callbacks(execute=True):
        send_order_confirmation(order)
        send_order_confirmation(order)
    assert len(customer_mails()) == 1


@pytest.mark.django_db
def test_merchant_emails_are_styled_too(seller, two_parts, django_capture_on_commit_callbacks):
    from merchants.services import notify_new_fulfilments

    order = create_pending_order("kunde@example.com", [(two_parts[0], 1)])
    with django_capture_on_commit_callbacks(execute=True):
        mark_paid_and_split(order, shipping_address=ADDRESS)
        notify_new_fulfilments(order)
    msg = next(m for m in mail.outbox if m.to == ["a@example.com"])
    assert msg.alternatives and msg.alternatives[0][1] == "text/html"


def test_html_emails_use_the_shop_colours_only():
    """ADR 0017: the old placeholder palette is gone from every HTML email."""
    from pathlib import Path

    old = {"#0b5cad", "#5b6270", "#dcdfe5", "#16181d", "#f5f6f8", "#b3261e"}
    root = Path(__file__).resolve().parent.parent
    files = [p for p in root.glob("*/templates/**/email/*.html")]
    assert len(files) >= 5
    hits = [f"{p.relative_to(root)}: {c}" for p in files for c in old if c in p.read_text().lower()]
    assert hits == []
