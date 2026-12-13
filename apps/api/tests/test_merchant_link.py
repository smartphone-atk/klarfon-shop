import datetime as dt
import hashlib
import re

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from audit.models import AuditLog
from merchants.services import notify_new_fulfilments
from orders.models import Fulfilment, Order
from orders.services import create_pending_order, mark_paid_and_split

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
LINK = re.compile(r"https?://[^\s\"<>]+/haendler/auftrag/([A-Za-z0-9_-]{40,})/")


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()


@pytest.fixture
def paid_order(two_parts, django_capture_on_commit_callbacks, settings):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 2), (b, 1)])
    with django_capture_on_commit_callbacks(execute=True):
        mark_paid_and_split(order, shipping_address=ADDRESS)
        notify_new_fulfilments(order)
    return order


def tokens_by_merchant(order):
    """Read each merchant's link from the email that merchant received."""
    found = {}
    for message in mail.outbox:
        match = LINK.search(message.body)
        if match:
            found[message.to[0]] = match.group(1)
    return found


def fulfilment_for(order, email):
    return Fulfilment.objects.get(order=order, merchant__contact_email=email)


def page(client, token):
    return client.get(f"/haendler/auftrag/{token}/")


def post(client, token, **data):
    return client.post(f"/haendler/auftrag/{token}/", data)


# --- email -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_each_merchant_gets_one_email_with_only_their_share(paid_order):
    assert sorted(m.to[0] for m in mail.outbox) == ["a@example.com", "b@example.com"]
    msg_a = next(m for m in mail.outbox if m.to == ["a@example.com"])
    assert paid_order.number in msg_a.subject
    assert "Teil display-a" in msg_a.body and "2 x" in msg_a.body
    assert "Teil akku-deckel-b" not in msg_a.body  # B's item
    assert "Erika Mustermann" in msg_a.body and "10117 Berlin" in msg_a.body
    assert "kunde@example.com" not in msg_a.body  # no customer email
    assert "60,00" in msg_a.body  # purchase price per unit (60 % of net)


@pytest.mark.django_db
def test_links_are_stored_only_as_hashes(paid_order):
    tokens = tokens_by_merchant(paid_order)
    for email, token in tokens.items():
        f = fulfilment_for(paid_order, email)
        assert f.access_token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert f.notified_at is not None


@pytest.mark.django_db
def test_no_email_before_the_transaction_commits(two_parts):
    a, _ = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1)])
    mark_paid_and_split(order, shipping_address=ADDRESS)
    notify_new_fulfilments(order)  # inside the test transaction: not committed yet
    assert mail.outbox == []


# --- isolation (required: the build fails if this breaks) -------------------------------


@pytest.mark.django_db
def test_link_of_a_cannot_read_b(client, paid_order):
    tokens = tokens_by_merchant(paid_order)
    html = page(client, tokens["a@example.com"]).content.decode()
    assert "Teil display-a" in html
    assert "Teil akku-deckel-b" not in html
    assert "Haendler B" not in html


@pytest.mark.django_db
def test_link_of_a_cannot_change_b(client, paid_order):
    tokens = tokens_by_merchant(paid_order)
    b = fulfilment_for(paid_order, "b@example.com")
    # Try to smuggle B's id into A's form posts.
    for action in (
        {"action": "confirm"},
        {"action": "ship", "carrier": "DHL", "tracking_number": "1"},
        {"action": "reject", "reason": "x"},
    ):
        post(client, tokens["a@example.com"], fulfilment=b.pk, fulfilment_id=b.pk, **action)
    b.refresh_from_db()
    assert b.status == "awaiting_merchant"
    assert b.tracking_number == ""


@pytest.mark.django_db
@pytest.mark.parametrize("token", ["", "x", "a" * 43, "../../admin"])
def test_unknown_links_are_404(client, paid_order, token):
    assert client.get(f"/haendler/auftrag/{token}/").status_code == 404


# --- actions ----------------------------------------------------------------------------


@pytest.mark.django_db
def test_confirm_then_ship(client, paid_order):
    tokens = tokens_by_merchant(paid_order)
    token = tokens["a@example.com"]
    assert post(client, token, action="confirm").status_code == 302
    f = fulfilment_for(paid_order, "a@example.com")
    assert f.status == "confirmed"
    entry = AuditLog.objects.filter(action="fulfilment.status").latest("id")
    assert entry.actor_label == "merchant"
    res = post(client, token, action="ship", carrier="DHL", tracking_number="00340434")
    assert res.status_code == 302
    f.refresh_from_db()
    assert (f.status, f.carrier, f.tracking_number) == ("shipped", "DHL", "00340434")


@pytest.mark.django_db
def test_ship_requires_carrier_and_tracking(client, paid_order):
    token = tokens_by_merchant(paid_order)["a@example.com"]
    post(client, token, action="confirm")
    res = post(client, token, action="ship", carrier="DHL", tracking_number="")
    assert res.status_code == 400
    assert fulfilment_for(paid_order, "a@example.com").status == "confirmed"


@pytest.mark.django_db
def test_ship_directly_from_awaiting_confirms_first(client, paid_order):
    token = tokens_by_merchant(paid_order)["a@example.com"]
    post(client, token, action="ship", carrier="DHL", tracking_number="123")
    assert fulfilment_for(paid_order, "a@example.com").status == "shipped"


@pytest.mark.django_db
def test_order_completes_when_both_merchants_ship(client, paid_order):
    for token in tokens_by_merchant(paid_order).values():
        post(client, token, action="ship", carrier="DHL", tracking_number="1")
    paid_order.refresh_from_db()
    assert paid_order.status == "completed"


@pytest.mark.django_db
def test_reject_needs_a_reason_and_alerts_the_team(
    client, paid_order, django_capture_on_commit_callbacks
):
    token = tokens_by_merchant(paid_order)["a@example.com"]
    mail.outbox.clear()
    assert post(client, token, action="reject", reason="").status_code == 400
    with django_capture_on_commit_callbacks(execute=True):
        res = post(client, token, action="reject", reason="Nicht mehr lieferbar")
    assert res.status_code == 302
    f = fulfilment_for(paid_order, "a@example.com")
    assert f.status == "rejected"
    assert f.rejection_reason == "Nicht mehr lieferbar"
    assert [m.to for m in mail.outbox] == [["team@klarfon.example"]]
    assert paid_order.number in mail.outbox[0].subject


@pytest.mark.django_db
def test_finished_fulfilment_is_read_only(client, paid_order):
    token = tokens_by_merchant(paid_order)["a@example.com"]
    post(client, token, action="ship", carrier="DHL", tracking_number="1")
    html = page(client, token).content.decode()
    assert "<form" not in html
    assert post(client, token, action="reject", reason="zu spaet").status_code == 409
    assert fulfilment_for(paid_order, "a@example.com").status == "shipped"


@pytest.mark.django_db
def test_expired_link_is_gone(client, paid_order):
    token = tokens_by_merchant(paid_order)["a@example.com"]
    Fulfilment.objects.filter(merchant__contact_email="a@example.com").update(
        link_expires_at=timezone.now() - dt.timedelta(minutes=1)
    )
    assert page(client, token).status_code == 410
    assert post(client, token, action="confirm").status_code == 410
    assert fulfilment_for(paid_order, "a@example.com").status == "awaiting_merchant"


@pytest.mark.django_db
def test_link_lifetime_follows_policy(paid_order):
    f = fulfilment_for(paid_order, "a@example.com")
    lifetime = f.link_expires_at - f.created_at
    assert dt.timedelta(days=13, hours=23) < lifetime <= dt.timedelta(days=14, minutes=1)


@pytest.mark.django_db
def test_posts_need_a_csrf_token(paid_order):
    token = tokens_by_merchant(paid_order)["a@example.com"]
    strict = Client(enforce_csrf_checks=True)
    assert strict.post(f"/haendler/auftrag/{token}/", {"action": "confirm"}).status_code == 403
    assert fulfilment_for(paid_order, "a@example.com").status == "awaiting_merchant"


@pytest.mark.django_db
def test_requests_are_rate_limited(client, paid_order, settings):
    settings.MERCHANT_LINK_RATE = (5, 60)
    codes = [client.get("/haendler/auftrag/" + "z" * 43 + "/").status_code for _ in range(7)]
    assert codes[:5] == [404] * 5
    assert codes[5:] == [429, 429]


@pytest.mark.django_db
def test_page_is_not_indexed_and_keeps_the_link_from_other_sites(client, paid_order):
    token = tokens_by_merchant(paid_order)["a@example.com"]
    res = page(client, token)
    assert res["X-Robots-Tag"] == "noindex, nofollow"
    assert res["Referrer-Policy"] == "same-origin"


@pytest.mark.django_db
def test_paid_webhook_triggers_merchant_emails(
    client, two_parts, webhook_secret, django_capture_on_commit_callbacks
):
    from tests.conftest import checkout_event, signed_event

    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1), (b, 1)])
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
    assert Order.objects.get().status == "paid"
    merchant_mails = [m.to[0] for m in mail.outbox if m.to[0] != "kunde@example.com"]
    assert sorted(merchant_mails) == ["a@example.com", "b@example.com"]


@pytest.mark.django_db
def test_browser_style_post_with_origin_header_is_accepted(paid_order):
    # Real browsers send Origin on form posts; the test client normally does not.
    token = tokens_by_merchant(paid_order)["a@example.com"]
    browser = Client(enforce_csrf_checks=True)
    url = f"/haendler/auftrag/{token}/"
    browser.get(url)
    csrf = browser.cookies["csrftoken"].value
    res = browser.post(
        url, {"action": "confirm", "csrfmiddlewaretoken": csrf}, HTTP_ORIGIN="http://testserver"
    )
    assert res.status_code == 302
    assert fulfilment_for(paid_order, "a@example.com").status == "confirmed"
    res = browser.post(url, {"action": "ship", "csrfmiddlewaretoken": csrf}, HTTP_ORIGIN="null")
    assert res.status_code == 403  # what "no-referrer" would have caused


@pytest.mark.django_db
def test_page_marks_the_current_step(client, paid_order):
    import re

    token = tokens_by_merchant(paid_order)["a@example.com"]

    def current():
        html = page(client, token).content.decode()
        return re.search(r'<li[^>]*aria-current="step"[^>]*>\s*([^<]+)', html).group(1).strip()

    assert current() == "Bestätigen"
    post(client, token, action="confirm")
    assert current() == "Versenden"
    post(client, token, action="ship", carrier="DHL", tracking_number="1")
    assert current() == "Versendet"
