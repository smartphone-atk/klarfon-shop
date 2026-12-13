import datetime as dt

import pytest
from django.core import mail
from django.utils import timezone

from content.models import LegalPage, LegalPageVersion
from content.render import render_text
from invoicing.models import SellerProfile


def version(slug, body, days_ago=1, title=None):
    page, _ = LegalPage.objects.get_or_create(slug=slug)
    return LegalPageVersion.objects.create(
        page=page,
        title=title or slug.upper(),
        body=body,
        effective_from=timezone.now() - dt.timedelta(days=days_ago),
    )


def test_render_text_is_safe_and_structured():
    html = render_text(
        "## Überschrift\n\nErster <b>Absatz</b>\nmit Umbruch\n\n- Punkt A\n- Punkt B"
    )
    assert "<h2>Überschrift</h2>" in html
    assert "<p>Erster &lt;b&gt;Absatz&lt;/b&gt;<br>mit Umbruch</p>" in html
    assert "<ul><li>Punkt A</li><li>Punkt B</li></ul>" in html
    assert "<b>" not in html


@pytest.mark.django_db
def test_current_version_is_the_latest_in_force(client):
    version("agb", "Alt", days_ago=10)
    version("agb", "Gilt jetzt", days_ago=1)
    version("agb", "Zukunft", days_ago=-5)
    body = client.get("/api/v1/legal/agb/").json()
    assert "Gilt jetzt" in body["html"]
    assert body["version"] == 2
    assert body["title"] == "AGB"


@pytest.mark.django_db
def test_unknown_or_unpublished_page_is_404(client):
    assert client.get("/api/v1/legal/gibt-es-nicht/").status_code == 404
    version("datenschutz", "Später", days_ago=-1)
    assert client.get("/api/v1/legal/datenschutz/").status_code == 404


@pytest.mark.django_db
def test_versions_are_numbered_and_never_edited():
    v1 = version("widerruf", "Eins")
    v2 = version("widerruf", "Zwei")
    assert (v1.number, v2.number) == (1, 2)
    v1.body = "geändert"
    with pytest.raises(PermissionError):
        v1.save()


@pytest.mark.django_db
def test_checkout_snapshots_agb_and_withdrawal_versions(client, two_parts):
    from unittest import mock

    from orders.models import Order

    agb = version("agb", "AGB Text")
    wid = version("widerruf", "Widerruf Text")
    client.post(
        "/api/v1/cart/lines/",
        {"slug": two_parts[0].slug, "qty": 1},
        content_type="application/json",
    )
    session = {"id": "cs_x", "url": "https://checkout.stripe.com/x"}
    with mock.patch("payments.stripe_client.create_checkout_session", return_value=session):
        client.post(
            "/api/v1/checkout/", {"email": "k@example.com"}, content_type="application/json"
        )
    order = Order.objects.get()
    assert (order.agb_version, order.withdrawal_version) == (agb, wid)
    version("agb", "Neue AGB")
    order.refresh_from_db()
    assert order.agb_version == agb


@pytest.mark.django_db
def test_confirmation_email_contains_the_snapshot_texts(
    two_parts, django_capture_on_commit_callbacks
):
    from notifications.services import send_order_confirmation
    from orders.services import create_pending_order, mark_paid_and_split

    SellerProfile.objects.create(
        pk=1,
        legal_name="Klarfon",
        street="Weg 1",
        postal_code="10115",
        city="Berlin",
        tax_number="1",
    )
    version("agb", "## AGB\n\nUnsere Bedingungen.")
    version("widerruf", "## Widerrufsbelehrung\n\nSie haben das Recht ...")
    order = create_pending_order("kunde@example.com", [(two_parts[0], 1)])
    mark_paid_and_split(order)
    with django_capture_on_commit_callbacks(execute=True):
        send_order_confirmation(order)
    (msg,) = [m for m in mail.outbox if m.to == ["kunde@example.com"]]
    assert "Unsere Bedingungen." in msg.body and "Sie haben das Recht" in msg.body
    html = msg.alternatives[0][0]
    assert "Unsere Bedingungen." in html and "[Platzhalter]" not in html
