"""Monthly statement and payout per merchant (ADR 0010, ADR 0025).

What Klarfon owes a merchant for a month: the frozen purchase prices of the lines it
shipped that month, minus returns refunded that month when its contract says so.
Purchase prices are net; VAT is added per line at the line's own rate, nothing for a
Kleinunternehmer. Whether this becomes the merchant's invoice or a Klarfon credit note
(Gutschrift) is a decision for the tax advisor; this is the data for either.
"""

import csv
import datetime as dt
import io
from dataclasses import dataclass, field

from django.db import IntegrityError, transaction
from django.utils import timezone

from audit.services import record
from catalog.models import Merchant
from orders.models import Fulfilment, OrderLine
from payments.models import RefundLine
from payments.refunds import REFUNDED
from pricing.money import apply_basis_points, format_amount

from .models import MerchantPayout

SHIPPED = "Versand"
RETURNED = "Rücksendung"
HEADER = [
    "Datum",
    "Art",
    "Bestellung",
    "Artikel",
    "Art.-Nr.",
    "Menge",
    "Einkaufspreis Stück netto (EUR)",
    "Netto (EUR)",
    "USt-Satz",
    "USt (EUR)",
]


class PayoutError(Exception):
    pass


@dataclass(frozen=True)
class Row:
    kind: str
    date: dt.datetime
    order_number: str
    title: str
    sku: str
    qty: int  # negative for a return
    unit_net_cents: int
    net_cents: int
    vat_rate_bp: int
    vat_cents: int
    missing_price: bool


@dataclass
class Statement:
    merchant: Merchant
    year: int
    month: int
    rows: list = field(default_factory=list)
    payout: MerchantPayout | None = None

    @property
    def net_cents(self):
        return sum(r.net_cents for r in self.rows)

    @property
    def vat_by_rate(self):
        rates = {}
        for r in self.rows:
            if r.vat_rate_bp:
                rates[r.vat_rate_bp] = rates.get(r.vat_rate_bp, 0) + r.vat_cents
        return dict(sorted(rates.items()))

    @property
    def vat_cents(self):
        return sum(r.vat_cents for r in self.rows)

    @property
    def gross_cents(self):
        return self.net_cents + self.vat_cents

    @property
    def missing(self):
        return sum(r.missing_price for r in self.rows)

    @property
    def difference_cents(self):
        """Owed now minus paid; None while the month is not paid."""
        return None if self.payout is None else self.gross_cents - self.payout.gross_cents


def month_bounds(year, month):
    tz = timezone.get_current_timezone()
    start = dt.datetime(year, month, 1, tzinfo=tz)
    end = dt.datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=tz)
    return start, end


def _signed_vat(net_cents, rate_bp):
    """VAT on one line, half up on the amount, with the sign of the line."""
    vat = apply_basis_points(abs(net_cents), rate_bp)
    return -vat if net_cents < 0 else vat


def _row(merchant, kind, when, line, qty):
    unit = line.purchase_unit_cents
    net = (unit or 0) * qty
    rate = 0 if merchant.vat_status == Merchant.VatStatus.KLEINUNTERNEHMER else line.vat_rate_bp
    return Row(
        kind=kind,
        date=when,
        order_number=line.order.number,
        title=line.title,
        sku=line.offer.merchant_sku,
        qty=qty,
        unit_net_cents=unit or 0,
        net_cents=net,
        vat_rate_bp=rate,
        vat_cents=_signed_vat(net, rate),
        missing_price=unit is None,
    )


def build_statement(merchant, year, month):
    start, end = month_bounds(year, month)
    shipped = (
        OrderLine.objects.filter(
            fulfilment__merchant=merchant,
            fulfilment__status=Fulfilment.Status.SHIPPED,
            fulfilment__shipped_at__gte=start,
            fulfilment__shipped_at__lt=end,
        )
        .select_related("fulfilment", "order", "offer")
        .order_by("fulfilment__shipped_at", "pk")
    )
    rows = [_row(merchant, SHIPPED, li.fulfilment.shipped_at, li, li.qty) for li in shipped]
    if merchant.returns_deducted:
        # Only lines that were shipped were ever owed; settled_at is set once the money
        # is back with the customer (payments/refunds.py).
        returned = (
            RefundLine.objects.filter(
                order_line__fulfilment__merchant=merchant,
                order_line__fulfilment__status=Fulfilment.Status.SHIPPED,
                refund__status__in=REFUNDED,
                refund__settled_at__gte=start,
                refund__settled_at__lt=end,
            )
            .select_related("refund", "order_line__order", "order_line__offer")
            .order_by("refund__settled_at", "pk")
        )
        rows += [
            _row(merchant, RETURNED, rl.refund.settled_at, rl.order_line, -rl.qty)
            for rl in returned
        ]
    payout = MerchantPayout.objects.filter(merchant=merchant, year=year, month=month).first()
    return Statement(merchant, year, month, rows, payout)


def month_overview(year, month):
    """Statements of all active merchants, plus inactive ones with rows or a payout."""
    statements = []
    for merchant in Merchant.objects.order_by("name"):
        s = build_statement(merchant, year, month)
        if merchant.active or s.rows or s.payout:
            statements.append(s)
    return statements


def record_payout(merchant, year, month, *, paid_on, reference, actor=None):
    reference = (reference or "").strip()
    if not reference:
        raise PayoutError("Bitte eine Referenz angeben (z. B. Verwendungszweck).")
    with transaction.atomic():
        s = build_statement(merchant, year, month)
        if s.payout is not None:
            raise PayoutError(f"{month:02d}/{year} ist schon als bezahlt erfasst.")
        if s.missing:
            raise PayoutError(f"{s.missing} Position(en) ohne Einkaufspreis. Bitte zuerst klären.")
        if s.gross_cents <= 0:
            raise PayoutError("Nichts zu zahlen in diesem Monat.")
        try:
            with transaction.atomic():
                payout = MerchantPayout.objects.create(
                    merchant=merchant,
                    year=year,
                    month=month,
                    net_cents=s.net_cents,
                    vat_cents=s.vat_cents,
                    gross_cents=s.gross_cents,
                    paid_on=paid_on,
                    reference=reference[:100],
                    recorded_by=actor,
                )
        except IntegrityError as exc:  # recorded at the same moment by someone else
            raise PayoutError(f"{month:02d}/{year} ist schon als bezahlt erfasst.") from exc
        record(
            "payout.record",
            payout,
            after={
                "merchant": merchant.pk,
                "month": f"{year}-{month:02d}",
                "net_cents": payout.net_cents,
                "vat_cents": payout.vat_cents,
                "gross_cents": payout.gross_cents,
                "paid_on": paid_on.isoformat(),
                "reference": payout.reference,
            },
            actor=actor,
        )
    return payout


def _rate(bp):
    whole, rest = divmod(bp, 100)
    return f"{whole} %" if not rest else f"{whole},{rest:02d}".rstrip("0") + " %"


def statement_csv(s):
    buf = io.StringIO()
    buf.write("﻿")  # BOM so Excel opens umlauts correctly
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(HEADER)
    for r in s.rows:
        writer.writerow(
            [
                timezone.localtime(r.date).strftime("%d.%m.%Y"),
                r.kind,
                r.order_number,
                r.title,
                r.sku,
                str(r.qty),
                "FEHLT" if r.missing_price else format_amount(r.unit_net_cents),
                format_amount(r.net_cents),
                _rate(r.vat_rate_bp) if r.vat_rate_bp else "–",
                format_amount(r.vat_cents),
            ]
        )

    def total(label, amount):
        # Label in the "Bestellung" column, amount in the last one.
        writer.writerow(["", "", label, *[""] * (len(HEADER) - 4), amount])

    if s.missing:
        total(f"{s.missing} Position(en) ohne Einkaufspreis, Summe unvollständig", "")
    total("Netto", format_amount(s.net_cents))
    for bp, cents in s.vat_by_rate.items():
        total(f"USt {_rate(bp)}", format_amount(cents))
    total("Zu zahlen (brutto)", format_amount(s.gross_cents))
    if s.payout:
        paid_on = s.payout.paid_on.strftime("%d.%m.%Y")
        total(f"Bezahlt am {paid_on} ({s.payout.reference})", format_amount(s.payout.gross_cents))
        if s.difference_cents:
            total("Differenz seit der Zahlung", format_amount(s.difference_cents))
    return buf.getvalue()
