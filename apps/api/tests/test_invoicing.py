import datetime as dt
import hashlib

import pytest
from django.db import DatabaseError, connection, transaction

from invoicing.models import Invoice, SellerProfile
from invoicing.services import InvoiceBlocked, cancel_invoice, issue_invoice
from orders.services import create_pending_order, mark_paid_and_split

BUYER = {
    "name": "Erika Mustermann",
    "email": "kunde@example.com",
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
        email="rechnung@klarfon.example",
    )


@pytest.fixture
def paid(two_parts):
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 2), (b, 1)])
    order.billing_address = BUYER
    order.save()
    mark_paid_and_split(order)
    order.refresh_from_db()
    return order


@pytest.mark.django_db
def test_invoice_snapshots_seller_buyer_and_lines(seller, paid):
    inv = issue_invoice(paid)
    assert inv.number.startswith(f"RE-{inv.issued_at.year}-")
    assert inv.seller["legal_name"] == "Klarfon GmbH (Beispiel)"
    assert inv.seller["tax_number"] == "12/345/67890"
    assert inv.buyer["name"] == "Erika Mustermann"
    assert [(line["title"], line["qty"]) for line in inv.lines] == [
        ("Teil display-a", 2),
        ("Teil akku-deckel-b", 1),
    ]
    assert all(line["vat_rate_bp"] == 1900 for line in inv.lines)


@pytest.mark.django_db
def test_invoice_totals_match_the_order(seller, paid):
    inv = issue_invoice(paid)
    assert (inv.net_cents, inv.vat_cents, inv.gross_cents) == (
        paid.net_cents,
        paid.vat_cents,
        paid.total_cents,
    )
    assert sum(r["net_cents"] for r in inv.vat_breakdown) == inv.net_cents
    assert sum(r["vat_cents"] for r in inv.vat_breakdown) == inv.vat_cents
    assert inv.vat_breakdown == [
        {"rate_bp": 1900, "net_cents": paid.net_cents, "vat_cents": paid.vat_cents}
    ]


@pytest.mark.django_db
def test_numbers_are_sequential_without_gaps(seller, two_parts):
    numbers = []
    for _ in range(3):
        order = create_pending_order("k@example.com", [(two_parts[0], 1)])
        mark_paid_and_split(order)
        numbers.append(issue_invoice(order).number)
    seqs = [int(n.rsplit("-", 1)[1]) for n in numbers]
    assert seqs == [seqs[0], seqs[0] + 1, seqs[0] + 2]


@pytest.mark.django_db
def test_rolled_back_invoice_does_not_use_up_a_number(seller, two_parts):
    first = create_pending_order("k@example.com", [(two_parts[0], 1)])
    mark_paid_and_split(first)
    n1 = issue_invoice(first).number
    second = create_pending_order("k@example.com", [(two_parts[0], 1)])
    mark_paid_and_split(second)
    with pytest.raises(RuntimeError), transaction.atomic():
        issue_invoice(second)
        raise RuntimeError("payment rolled back")
    n2 = issue_invoice(second).number
    assert int(n2.rsplit("-", 1)[1]) == int(n1.rsplit("-", 1)[1]) + 1


@pytest.mark.django_db
def test_issuing_twice_returns_the_same_invoice(seller, paid):
    assert issue_invoice(paid).pk == issue_invoice(paid).pk
    assert Invoice.objects.filter(order=paid, kind="invoice").count() == 1


@pytest.mark.django_db
def test_unpaid_orders_get_no_invoice(seller, two_parts):
    order = create_pending_order("k@example.com", [(two_parts[0], 1)])
    with pytest.raises(InvoiceBlocked):
        issue_invoice(order)


@pytest.mark.django_db
def test_incomplete_seller_profile_blocks_invoicing(paid):
    with pytest.raises(InvoiceBlocked):
        issue_invoice(paid)  # no SellerProfile yet
    SellerProfile.objects.create(
        pk=1, legal_name="Klarfon", street="", postal_code="", city="", country="DE"
    )
    with pytest.raises(InvoiceBlocked):
        issue_invoice(paid)
    assert Invoice.objects.count() == 0


@pytest.mark.django_db
def test_invoices_cannot_be_changed_or_deleted(seller, paid):
    inv = issue_invoice(paid)
    inv.gross_cents = 1
    with pytest.raises(PermissionError):
        inv.save()
    with pytest.raises(PermissionError):
        inv.delete()
    # Also enforced by the database, whatever the code path.
    for sql in (
        "UPDATE invoicing_invoice SET gross_cents = 1 WHERE id = %s",
        "DELETE FROM invoicing_invoice WHERE id = %s",
    ):
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
            cur.execute(sql, [inv.pk])
    inv.refresh_from_db()
    assert inv.gross_cents == paid.total_cents


@pytest.mark.django_db
def test_pdf_is_stored_with_its_hash(seller, paid):
    inv = issue_invoice(paid)
    data = inv.pdf.read()
    assert data.startswith(b"%PDF")
    assert hashlib.sha256(data).hexdigest() == inv.pdf_sha256
    for needle in [
        inv.number,
        "Klarfon GmbH (Beispiel)",
        "12/345/67890",
        "Erika Mustermann",
        "Teil display-a",
    ]:
        # PDF text strings escape brackets as \( and \).
        escaped = needle.replace("(", "\\(").replace(")", "\\)")
        assert escaped.encode("cp1252") in data, needle


@pytest.mark.django_db
def test_cancellation_is_a_new_document_with_negative_amounts(seller, paid):
    inv = issue_invoice(paid)
    storno = cancel_invoice(inv, reason="Bestellung storniert")
    assert storno.kind == "cancellation"
    assert storno.cancels == inv
    assert storno.number != inv.number
    assert (storno.net_cents, storno.vat_cents, storno.gross_cents) == (
        -inv.net_cents,
        -inv.vat_cents,
        -inv.gross_cents,
    )
    with pytest.raises(InvoiceBlocked):
        cancel_invoice(inv, reason="zweimal")


@pytest.mark.django_db
def test_shipping_fee_becomes_an_invoice_line(seller, two_parts):
    from orders.models import ShippingPolicy

    ShippingPolicy.objects.update_or_create(pk=1, defaults={"fee_cents": 595})
    order = create_pending_order("k@example.com", [(two_parts[0], 1)])
    mark_paid_and_split(order)
    inv = issue_invoice(order)
    assert inv.lines[-1]["title"] == "Versand"
    assert inv.lines[-1]["line_gross_cents"] == 595
    assert inv.gross_cents == 11900 + 595
    assert inv.net_cents + inv.vat_cents == inv.gross_cents


@pytest.mark.django_db
def test_issue_date_and_delivery_note(seller, paid):
    inv = issue_invoice(paid)
    assert inv.issued_at.date() <= dt.date.today()
    assert inv.delivery_note  # wording for the delivery date, to confirm with the tax advisor
