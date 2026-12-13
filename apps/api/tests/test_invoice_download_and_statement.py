import csv
import io

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from invoicing.models import SellerProfile
from invoicing.services import issue_invoice
from notifications.services import order_link
from orders.models import Fulfilment
from orders.services import create_pending_order, issue_access_code, mark_paid_and_split


@pytest.fixture
def invoiced(two_parts):
    SellerProfile.objects.create(
        pk=1,
        legal_name="Klarfon GmbH (Beispiel)",
        street="Beispielstraße 1",
        postal_code="10115",
        city="Berlin",
        country="DE",
        tax_number="12/345/67890",
    )
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 2), (b, 1)])
    code = issue_access_code(order)
    mark_paid_and_split(order)
    return order, code, issue_invoice(order)


@pytest.mark.django_db
def test_guest_can_download_the_invoice_with_either_code(client, invoiced):
    order, checkout_code, inv = invoiced
    for code in (checkout_code, order_link(order).split("code=")[1]):
        res = client.get(f"/api/v1/orders/{order.number}/rechnung/", {"code": code})
        assert res.status_code == 200
        assert res["Content-Type"] == "application/pdf"
        assert b"".join(res.streaming_content).startswith(b"%PDF")


@pytest.mark.django_db
def test_invoice_download_needs_the_right_code(client, invoiced):
    order, _, _ = invoiced
    assert client.get(f"/api/v1/orders/{order.number}/rechnung/", {"code": "x"}).status_code == 404
    assert client.get(f"/api/v1/orders/{order.number}/rechnung/").status_code == 404


@pytest.mark.django_db
def test_order_page_api_names_the_invoice(client, invoiced):
    order, code, inv = invoiced
    body = client.get(f"/api/v1/orders/{order.number}/", {"code": code}).json()
    assert body["invoice_number"] == inv.number


@pytest.fixture
def staff_client(client, db):
    user = get_user_model().objects.create_superuser("chef", "chef@example.com", "x-test-only")
    client.force_login(user)
    return client


@pytest.mark.django_db
def test_merchant_statement_lists_shipped_lines_of_the_month(staff_client, invoiced, merchants):
    order, _, _ = invoiced
    a_ful = order.fulfilments.get(merchant=merchants[0])
    now = timezone.now()
    Fulfilment.objects.filter(pk=a_ful.pk).update(status="shipped", shipped_at=now)
    res = staff_client.get(
        f"/admin/catalog/merchant/{merchants[0].pk}/statement/{now.year}/{now.month}/"
    )
    assert res.status_code == 200
    assert res["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(res.content.decode("utf-8-sig")), delimiter=";"))
    header, line, *totals = rows
    assert header[:3] == ["Datum", "Art", "Bestellung"]
    assert line[1:3] == ["Versand", order.number] and line[5] == "2"
    assert line[6] == "60,00" and line[7] == "120,00"
    assert [t[2] for t in totals] == ["Netto", "USt 19 %", "Zu zahlen (brutto)"]
    assert totals[-1][-1] == "142,80"
    # Merchant B shipped nothing this month.
    res_b = staff_client.get(
        f"/admin/catalog/merchant/{merchants[1].pk}/statement/{now.year}/{now.month}/"
    )
    rows_b = list(csv.reader(io.StringIO(res_b.content.decode("utf-8-sig")), delimiter=";"))
    assert [r[2] for r in rows_b[1:]] == ["Netto", "Zu zahlen (brutto)"]  # zero totals


@pytest.mark.django_db
def test_statement_requires_staff(client, merchants):
    now = timezone.now()
    res = client.get(f"/admin/catalog/merchant/{merchants[0].pk}/statement/{now.year}/{now.month}/")
    assert res.status_code == 302  # to the admin login
