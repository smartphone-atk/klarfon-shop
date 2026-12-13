from django.contrib import admin

from .models import Payment, Refund, RefundLine, WebhookEvent


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ["stripe_event_id", "type", "received_at"]
    readonly_fields = ["stripe_event_id", "type", "received_at"]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["order", "amount_cents", "status", "created_at"]
    readonly_fields = [
        "order",
        "stripe_payment_intent",
        "amount_cents",
        "currency",
        "status",
        "created_at",
    ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class RefundLineInline(admin.TabularInline):
    model = RefundLine
    extra = 0
    can_delete = False
    readonly_fields = ["order_line", "qty", "amount_cents"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    """Read-only: refunds are started on the order page ("Erstatten", ADR 0022)."""

    list_display = ["order", "amount_cents", "status", "reason", "created_at"]
    list_filter = ["status"]
    search_fields = ["order__number", "stripe_refund_id"]
    readonly_fields = [
        "order",
        "amount_cents",
        "shipping_cents",
        "reason",
        "status",
        "stripe_refund_id",
        "error",
        "failure_reason",
        "created_at",
        "settled_at",
        "manual_paid_on",
        "manual_method",
        "manual_reference",
    ]
    inlines = [RefundLineInline]
    change_form_template = "admin/payments/refund/change_form.html"

    def get_urls(self):
        from django.urls import path

        return [
            path(
                "<int:pk>/manuell/",
                self.admin_site.admin_view(self.manual_view),
                name="payments_refund_manual",
            )
        ] + super().get_urls()

    def manual_view(self, request, pk):
        """Record a refund paid by another way after a late Stripe failure (ADR 0026)."""
        import datetime as dt

        from django.contrib import messages
        from django.core.exceptions import PermissionDenied
        from django.shortcuts import get_object_or_404, redirect, render

        from pricing.money import format_eur

        from .refunds import RefundError, record_manual_refund

        if not request.user.has_perm("payments.add_refund"):
            raise PermissionDenied
        refund = get_object_or_404(Refund.objects.select_related("order"), pk=pk)
        error = ""
        if request.method == "POST":
            try:
                paid_on = dt.date.fromisoformat(request.POST.get("paid_on", ""))
                record_manual_refund(
                    refund,
                    paid_on=paid_on,
                    method=request.POST.get("method", ""),
                    reference=request.POST.get("reference", ""),
                    actor=request.user,
                )
            except ValueError:
                error = "Bitte ein gültiges Datum angeben."
            except RefundError as exc:
                error = str(exc)
            else:
                messages.success(
                    request, f"{format_eur(refund.amount_cents)} als manuell erstattet erfasst."
                )
                return redirect("admin:payments_refund_change", refund.pk)
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "original": refund,
            "title": f"Manuell erstattet: {refund.order.number}",
            "amount": format_eur(refund.amount_cents),
            "error": error,
            "due": refund.status == Refund.Status.MANUAL_DUE,
            "today": dt.date.today().isoformat(),
            "values": request.POST,
        }
        return render(request, "admin/payments/refund/manual.html", context)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.method in ("GET", "HEAD")

    def has_delete_permission(self, request, obj=None):
        return False


class RefundInline(admin.TabularInline):
    model = Refund
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ["amount_cents", "status", "reason", "created_at"]
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False
