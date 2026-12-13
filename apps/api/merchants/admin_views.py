"""Admin pages for merchant payouts (ADR 0025): the month overview and the CSV."""

import datetime as dt

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from catalog.models import Merchant
from pricing.money import format_eur

from .statement import PayoutError, build_statement, month_overview, record_payout, statement_csv


def _month(value):
    """'2026-10' -> (2026, 10). Empty: the previous month, the one usually paid."""
    if not value:
        first = timezone.localdate().replace(day=1)
        last = first - dt.timedelta(days=1)
        return last.year, last.month
    try:
        year, month = (int(x) for x in value.split("-"))
        dt.date(year, month, 1)
    except (TypeError, ValueError):
        return None
    return year, month


def _shift(year, month, by):
    index = year * 12 + month - 1 + by
    return index // 12, index % 12 + 1


def payouts_view(model_admin):
    def view(request):
        if not model_admin.has_view_permission(request):
            raise PermissionDenied
        picked = _month(request.GET.get("monat"))
        if picked is None:
            return HttpResponseBadRequest("Monat bitte als JJJJ-MM angeben.")
        year, month = picked
        if request.method == "POST":
            if not request.user.has_perm("merchants.add_merchantpayout"):
                raise PermissionDenied
            merchant = get_object_or_404(Merchant, pk=request.POST.get("merchant"))
            try:
                paid_on = dt.date.fromisoformat(request.POST.get("paid_on", ""))
                payout = record_payout(
                    merchant,
                    year,
                    month,
                    paid_on=paid_on,
                    reference=request.POST.get("reference", ""),
                    actor=request.user,
                )
            except ValueError:
                messages.error(request, "Bitte ein gültiges Zahlungsdatum angeben.")
            except PayoutError as exc:
                messages.error(request, f"{merchant.name}: {exc}")
            else:
                messages.success(
                    request,
                    f"{merchant.name}: {format_eur(payout.gross_cents)} für "
                    f"{month:02d}/{year} als bezahlt erfasst.",
                )
            return redirect(f"{request.path}?monat={year}-{month:02d}")

        statements = month_overview(year, month)
        context = {
            **model_admin.admin_site.each_context(request),
            "opts": model_admin.model._meta,
            "title": f"Abrechnung Händler {month:02d}/{year}",
            "rows": [
                {
                    "s": s,
                    "shipped": sum(r.qty for r in s.rows if r.qty > 0),
                    "returned": -sum(r.qty for r in s.rows if r.qty < 0),
                    "net": format_eur(s.net_cents),
                    "vat": format_eur(s.vat_cents),
                    "gross": format_eur(s.gross_cents),
                    "paid": format_eur(s.payout.gross_cents) if s.payout else "",
                    "difference": format_eur(s.difference_cents) if s.difference_cents else "",
                    "payable": not s.payout and not s.missing and s.gross_cents > 0,
                }
                for s in statements
            ],
            "total": format_eur(sum(s.gross_cents for s in statements)),
            "month_value": f"{year}-{month:02d}",
            "prev": "{}-{:02d}".format(*_shift(year, month, -1)),
            "next": "{}-{:02d}".format(*_shift(year, month, 1)),
            "year": year,
            "month": month,
            "today": timezone.localdate().isoformat(),
            "can_pay": request.user.has_perm("merchants.add_merchantpayout"),
        }
        return render(request, "admin/catalog/merchant/payouts.html", context)

    return view


def statement_view(request, pk, year, month):
    if not request.user.has_perm("catalog.view_merchant"):
        raise PermissionDenied
    merchant = get_object_or_404(Merchant, pk=pk)
    try:
        dt.date(year, month, 1)
    except ValueError:
        return HttpResponseBadRequest("Ungültiger Monat.")
    response = HttpResponse(
        statement_csv(build_statement(merchant, year, month)),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="abrechnung-{merchant.pk}-{year}-{month:02d}.csv"'
    )
    return response
