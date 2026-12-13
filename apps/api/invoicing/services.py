"""Klarfon's own invoicing. Numbers are gap-free per year and invoices never change.

Rules here are a technical implementation for review by the tax advisor before the
first real invoice (content per §14 UStG, delivery date wording, retention, shipping VAT).
"""

import hashlib
from collections import defaultdict

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from orders.models import Order
from pricing.money import split_gross

from .models import Invoice, InvoiceSequence, SellerProfile
from .pdf import render_invoice_pdf

DELIVERY_NOTE = "Lieferdatum entspricht dem Rechnungsdatum."


class InvoiceBlocked(Exception):
    """An invoice cannot be issued yet; a person has to act."""


def _next_number(year):
    InvoiceSequence.objects.get_or_create(year=year)
    seq = InvoiceSequence.objects.select_for_update().get(year=year)
    seq.last_number += 1
    seq.save(update_fields=["last_number"])
    return f"{settings.INVOICE_PREFIX}{year}-{seq.last_number:05d}"


def _line(title, qty, unit_gross, rate_bp):
    gross = unit_gross * qty
    net, vat = split_gross(gross, rate_bp)
    return {
        "title": title,
        "qty": qty,
        "unit_gross_cents": unit_gross,
        "line_gross_cents": gross,
        "vat_rate_bp": rate_bp,
        "line_net_cents": net,
        "line_vat_cents": vat,
    }


def _with_shipping(lines, shipping_cents):
    if shipping_cents:
        rates = {line["vat_rate_bp"] for line in lines}
        if len(rates) != 1:
            raise InvoiceBlocked("Shipping with mixed VAT rates: decision for the tax advisor.")
        lines.append(_line("Versand", 1, shipping_cents, rates.pop()))
    return lines


def _lines_for(order):
    lines = [
        _line(line.title, line.qty, line.unit_gross_cents, line.vat_rate_bp)
        for line in order.lines.order_by("pk")
    ]
    return _with_shipping(lines, order.shipping_cents)


def _breakdown(lines):
    by_rate = defaultdict(lambda: {"net_cents": 0, "vat_cents": 0})
    for line in lines:
        by_rate[line["vat_rate_bp"]]["net_cents"] += line["line_net_cents"]
        by_rate[line["vat_rate_bp"]]["vat_cents"] += line["line_vat_cents"]
    return [{"rate_bp": rate, **sums} for rate, sums in sorted(by_rate.items())]


def _buyer(order):
    data = order.billing_address or order.shipping_address or {}
    return {"name": data.get("name", ""), "address": data.get("address") or {}}


def _create(
    *, kind, order, seller, buyer, lines, delivery_note, cancels=None, replaces=None, reason=""
):
    now = timezone.now()
    breakdown = _breakdown(lines)
    inv = Invoice(
        number=_next_number(timezone.localtime(now).year),
        kind=kind,
        order=order,
        cancels=cancels,
        replaces=replaces,
        issued_at=now,
        seller=seller,
        buyer=buyer,
        lines=lines,
        vat_breakdown=breakdown,
        net_cents=sum(r["net_cents"] for r in breakdown),
        vat_cents=sum(r["vat_cents"] for r in breakdown),
        gross_cents=sum(line["line_gross_cents"] for line in lines),
        delivery_note=delivery_note,
        reason=reason,
    )
    data = render_invoice_pdf(inv)
    inv.pdf_sha256 = hashlib.sha256(data).hexdigest()
    inv.pdf = ContentFile(data, name=f"{inv.issued_at.year}/{inv.number}.pdf")
    inv.save()
    return inv


def issue_invoice(order):
    """The invoice for a paid order; issued once, returned again on repeat calls."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        existing = order.invoices.filter(kind=Invoice.Kind.INVOICE).first()
        if existing:
            return existing
        if order.status not in (Order.Status.PAID, Order.Status.COMPLETED):
            raise InvoiceBlocked(f"Order {order.number} is not paid.")
        seller = SellerProfile.objects.filter(pk=1).first()
        if seller is None or not seller.is_complete:
            raise InvoiceBlocked("Seller profile is incomplete (admin: Seller profile).")
        lines = _lines_for(order)
        inv = _create(
            kind=Invoice.Kind.INVOICE,
            order=order,
            seller=seller.snapshot(),
            buyer=_buyer(order),
            lines=lines,
            delivery_note=DELIVERY_NOTE,
        )
        if inv.gross_cents != order.total_cents:
            raise InvoiceBlocked(f"Invoice total differs from order {order.number}.")
        return inv


def cancel_invoice(invoice, *, reason):
    """Cancellation invoice with negated amounts. The original stays untouched."""
    with transaction.atomic():
        if invoice.kind != Invoice.Kind.INVOICE or invoice.cancellations.exists():
            raise InvoiceBlocked(f"{invoice.number} cannot be cancelled (again).")
        lines = [
            {
                **line,
                "qty": -line["qty"],
                "line_gross_cents": -line["line_gross_cents"],
                "line_net_cents": -line["line_net_cents"],
                "line_vat_cents": -line["line_vat_cents"],
            }
            for line in invoice.lines
        ]
        return _create(
            kind=Invoice.Kind.CANCELLATION,
            order=invoice.order,
            seller=invoice.seller,
            buyer=invoice.buyer,
            lines=lines,
            delivery_note=invoice.delivery_note,
            cancels=invoice,
            reason=reason,
        )


def invoice_in_force(order):
    """The newest invoice of the order that has not been cancelled, or None."""
    return (
        order.invoices.filter(kind=Invoice.Kind.INVOICE, cancellations__isnull=True)
        .order_by("-issued_at", "-pk")
        .first()
    )


def correct_invoice(order, *, kept, keep_shipping, reason):
    """After a refund (ADR 0022): cancel the invoice in force and, when the customer
    keeps something, issue a new invoice for exactly that. `kept` is a list of
    (OrderLine, qty) with qty > 0. Returns (cancellation, new invoice or None)."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        current = invoice_in_force(order)
        if current is None:
            raise InvoiceBlocked(f"Order {order.number} has no invoice in force.")
        storno = cancel_invoice(current, reason=reason)
        lines = [
            _line(line.title, qty, line.unit_gross_cents, line.vat_rate_bp)
            for line, qty in sorted(kept, key=lambda item: item[0].pk)
        ]
        if not lines:
            return storno, None
        lines = _with_shipping(lines, order.shipping_cents if keep_shipping else 0)
        seller = SellerProfile.objects.filter(pk=1).first()
        if seller is None or not seller.is_complete:
            raise InvoiceBlocked("Seller profile is incomplete (admin: Seller profile).")
        new = _create(
            kind=Invoice.Kind.INVOICE,
            order=order,
            seller=seller.snapshot(),
            buyer=current.buyer,
            lines=lines,
            delivery_note=current.delivery_note,
            replaces=current,
        )
        return storno, new
