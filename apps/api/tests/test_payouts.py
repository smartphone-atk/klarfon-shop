import csv
import datetime as dt
import io

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.utils import timezone

from audit.models import AuditLog
from catalog.models import Merchant
from merchants.models import MerchantPayout
from merchants.statement import PayoutError, build_statement, record_payout, statement_csv
from orders.models import Fulfilment, OrderLine
from orders.services import create_pending_order, mark_paid_and_split
from payments.models import Refund, RefundLine

FS = Fulfilment.Status
OCT = (2026, 10)
NOV = (2026, 11)


def at(year, month, day=15):
    return timezone.make_aware(dt.datetime(year, month, day, 12))


def ship(order, merchant, when):
    Fulfilment.objects.filter(order=order, merchant=merchant).update(
        status=FS.SHIPPED, shipped_at=when
    )


def refund(order_line, qty, *, settled, status=Refund.Status.SUCCEEDED):
    r = Refund.objects.create(
        order=order_line.order,
        amount_cents=order_line.unit_gross_cents * qty,
        reason="Rücksendung",
        status=status,
        settled_at=settled,
    )
    RefundLine.objects.create(
        refund=r, order_line=order_line, qty=qty, amount_cents=order_line.unit_gross_cents * qty
    )
    return r


@pytest.fixture
def sold(two_parts, merchants):
    """2 × display (merchant A, 60,00 € net each) and 1 × cover (merchant B, 12,00 €)."""
    a, b = two_parts
    order = create_pending_order("kunde@example.com", [(a, 2), (b, 1)])
    mark_paid_and_split(order)
    return order


def display_line(order):
    return order.lines.get(part__slug="display-a")


@pytest.mark.django_db
def test_shipped_lines_of_the_month_with_vat(sold, merchants):
    a, _ = merchants
    ship(sold, a, at(*OCT))
    s = build_statement(a, *OCT)
    assert [(r.kind, r.qty, r.unit_net_cents, r.net_cents) for r in s.rows] == [
        ("Versand", 2, 6000, 12000)
    ]
    assert s.net_cents == 12000
    assert s.vat_by_rate == {1900: 2280}
    assert s.gross_cents == 14280
    assert s.missing == 0


@pytest.mark.django_db
def test_other_months_and_unshipped_lines_are_left_out(sold, merchants):
    a, b = merchants
    ship(sold, a, at(*NOV))
    assert build_statement(a, *OCT).rows == []
    assert build_statement(b, *OCT).rows == []  # B has not shipped


@pytest.mark.django_db
def test_kleinunternehmer_get_no_vat(sold, merchants):
    a, _ = merchants
    Merchant.objects.filter(pk=a.pk).update(vat_status=Merchant.VatStatus.KLEINUNTERNEHMER)
    a.refresh_from_db()
    ship(sold, a, at(*OCT))
    s = build_statement(a, *OCT)
    assert s.vat_by_rate == {}
    assert s.gross_cents == s.net_cents == 12000


@pytest.mark.django_db
def test_vat_rate_comes_from_the_order_line_and_rounds_per_line(sold, merchants):
    a, _ = merchants
    # 7 % on 2 × 30,02 € = 60,04 € net is 4,2028 € -> 4,20 € (half up per line, ADR 0003).
    OrderLine.objects.filter(pk=display_line(sold).pk).update(
        vat_rate_bp=700, purchase_unit_cents=3002, qty=2
    )
    ship(sold, a, at(*OCT))
    s = build_statement(a, *OCT)
    assert s.net_cents == 6004
    assert s.vat_by_rate == {700: 420}
    assert s.gross_cents == 6424


@pytest.mark.django_db
def test_a_return_is_deducted_in_the_month_the_refund_went_through(sold, merchants):
    a, _ = merchants
    ship(sold, a, at(*OCT))
    refund(display_line(sold), 1, settled=at(*NOV, 3))
    assert build_statement(a, *OCT).net_cents == 12000  # the paid month stays
    nov = build_statement(a, *NOV)
    assert [(r.kind, r.qty, r.net_cents, r.vat_cents) for r in nov.rows] == [
        ("Rücksendung", -1, -6000, -1140)
    ]
    assert nov.gross_cents == -7140


@pytest.mark.django_db
def test_returns_are_not_deducted_when_the_merchant_is_set_so(sold, merchants):
    a, _ = merchants
    Merchant.objects.filter(pk=a.pk).update(returns_deducted=False)
    a.refresh_from_db()
    ship(sold, a, at(*OCT))
    refund(display_line(sold), 1, settled=at(*OCT, 20))
    assert [r.kind for r in build_statement(a, *OCT).rows] == ["Versand"]


@pytest.mark.django_db
def test_only_settled_refunds_of_shipped_lines_count(sold, merchants):
    a, b = merchants
    ship(sold, a, at(*OCT))
    refund(display_line(sold), 1, settled=None, status=Refund.Status.PENDING)
    refund(display_line(sold), 1, settled=None, status=Refund.Status.FAILED)
    # B's shipment was rejected: refunded, but it was never owed.
    Fulfilment.objects.filter(order=sold, merchant=b).update(status=FS.REJECTED)
    refund(sold.lines.get(part__slug="akku-deckel-b"), 1, settled=at(*OCT, 20))
    assert [r.kind for r in build_statement(a, *OCT).rows] == ["Versand"]
    assert build_statement(b, *OCT).rows == []


@pytest.mark.django_db
def test_a_missing_purchase_price_is_flagged_not_counted_as_zero(sold, merchants):
    a, _ = merchants
    OrderLine.objects.filter(pk=display_line(sold).pk).update(purchase_unit_cents=None)
    ship(sold, a, at(*OCT))
    s = build_statement(a, *OCT)
    assert s.missing == 1
    assert s.rows[0].missing_price
    with pytest.raises(PayoutError, match="Einkaufspreis"):
        record_payout(a, *OCT, paid_on=dt.date(2026, 11, 5), reference="Ü-1")


@pytest.mark.django_db
def test_recording_a_payout_freezes_the_amounts(sold, merchants, admin_user):
    a, _ = merchants
    ship(sold, a, at(*OCT))
    payout = record_payout(
        a, *OCT, paid_on=dt.date(2026, 11, 5), reference="Überweisung 17", actor=admin_user
    )
    assert (payout.net_cents, payout.vat_cents, payout.gross_cents) == (12000, 2280, 14280)
    assert AuditLog.objects.filter(action="payout.record").count() == 1
    with pytest.raises(PayoutError, match="schon"):
        record_payout(a, *OCT, paid_on=dt.date(2026, 11, 6), reference="nochmal")
    payout.reference = "geändert"
    with pytest.raises(PermissionError):
        payout.save()
    with pytest.raises(PermissionError):
        payout.delete()


@pytest.mark.django_db
def test_nothing_to_pay_cannot_be_marked_paid(merchants):
    a, _ = merchants
    with pytest.raises(PayoutError, match="Nichts"):
        record_payout(a, *OCT, paid_on=dt.date(2026, 11, 5), reference="x")


@pytest.mark.django_db
def test_a_change_after_payment_shows_as_a_difference(sold, merchants, two_parts):
    a, _ = merchants
    ship(sold, a, at(*OCT))
    record_payout(a, *OCT, paid_on=dt.date(2026, 11, 5), reference="Ü-1")
    assert build_statement(a, *OCT).difference_cents == 0
    late = create_pending_order("zwei@example.com", [(two_parts[0], 1)])
    mark_paid_and_split(late)
    ship(late, a, at(*OCT, 30))  # reported late, shipped in October
    s = build_statement(a, *OCT)
    assert s.payout.gross_cents == 14280
    assert s.difference_cents == 7140


@pytest.mark.django_db
def test_csv_lists_rows_vat_per_rate_gross_and_payout(sold, merchants):
    a, _ = merchants
    ship(sold, a, at(*OCT))
    refund(display_line(sold), 1, settled=at(*OCT, 20))
    record_payout(a, *OCT, paid_on=dt.date(2026, 11, 5), reference="Ü-1")
    text = statement_csv(build_statement(a, *OCT))
    assert text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(text[1:]), delimiter=";"))
    assert rows[0][:3] == ["Datum", "Art", "Bestellung"]
    assert rows[1][1] == "Versand" and rows[1][-3:] == ["120,00", "19 %", "22,80"]
    assert rows[2][1] == "Rücksendung" and rows[2][-3:] == ["-60,00", "19 %", "-11,40"]
    summary = {r[2]: r[-1] for r in rows[3:] if len(r) > 2}
    assert summary["Netto"] == "60,00"
    assert summary["USt 19 %"] == "11,40"
    assert summary["Zu zahlen (brutto)"] == "71,40"
    assert summary["Bezahlt am 05.11.2026 (Ü-1)"] == "71,40"


@pytest.fixture
def accountant(client, db):
    user = get_user_model().objects.create_user("buchhaltung", password="x", is_staff=True)
    user.user_permissions.add(
        Permission.objects.get(codename="view_merchant"),
        Permission.objects.get(codename="add_merchantpayout"),
    )
    client.force_login(user)
    return client


@pytest.mark.django_db
def test_overview_page_shows_each_merchant_and_marks_paid(accountant, sold, merchants):
    a, b = merchants
    ship(sold, a, at(*OCT))
    url = "/admin/catalog/merchant/abrechnung/?monat=2026-10"
    page = accountant.get(url)
    assert page.status_code == 200
    body = page.content.decode()
    assert a.name in body and b.name in body
    assert "142,80 €" in body
    res = accountant.post(
        url, {"merchant": a.pk, "paid_on": "2026-11-05", "reference": "Überweisung 17"}
    )
    assert res.status_code == 302
    payout = MerchantPayout.objects.get(merchant=a)
    assert (payout.year, payout.month, payout.gross_cents) == (2026, 10, 14280)
    assert "Überweisung 17" in accountant.get(url).content.decode()


@pytest.mark.django_db
def test_marking_paid_needs_the_permission(client, sold, merchants):
    user = get_user_model().objects.create_user("lager", password="x", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_merchant"))
    client.force_login(user)
    a, _ = merchants
    ship(sold, a, at(*OCT))
    url = "/admin/catalog/merchant/abrechnung/?monat=2026-10"
    assert client.get(url).status_code == 200
    res = client.post(url, {"merchant": a.pk, "paid_on": "2026-11-05", "reference": "x"})
    assert res.status_code == 403
    assert not MerchantPayout.objects.exists()


@pytest.mark.django_db
def test_overview_needs_the_admin(client):
    assert client.get("/admin/catalog/merchant/abrechnung/").status_code == 302
