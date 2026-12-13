from django.contrib import admin

from audit.admin import AuditedAdminMixin

from .models import Fulfilment, FulfilmentPolicy, Order, OrderLine, ShippingPolicy


class OrderLineInline(admin.TabularInline):
    model = OrderLine
    extra = 0
    can_delete = False
    readonly_fields = [f.name for f in OrderLine._meta.fields]


class FulfilmentInline(admin.TabularInline):
    model = Fulfilment
    extra = 0
    can_delete = False
    readonly_fields = ["merchant", "status", "confirmed_at", "shipped_at"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["number", "status", "gross_cents", "created_at"]
    list_filter = ["status"]
    search_fields = ["number", "email"]
    readonly_fields = [
        "number",
        "status",
        "gross_cents",
        "net_cents",
        "vat_cents",
        "stripe_session_id",
        "access_token_hash",
        "stripe_payment_intent",
        "created_at",
    ]
    inlines = [OrderLineInline, FulfilmentInline]
    change_form_template = "admin/orders/order/change_form.html"

    def get_inlines(self, request, obj):
        from payments.admin import RefundInline

        return [*self.inlines, RefundInline]

    def get_urls(self):
        from django.urls import path

        return [
            path(
                "<int:pk>/erstatten/",
                self.admin_site.admin_view(self.refund_view),
                name="orders_order_refund",
            ),
        ] + super().get_urls()

    def refund_view(self, request, pk):
        """Refund chosen lines through Stripe (ADR 0022). Lines that never shipped
        (rejected, timed out) are pre-filled; shipped ones only after a return."""
        from django.contrib import messages
        from django.core.exceptions import PermissionDenied
        from django.shortcuts import get_object_or_404, redirect
        from django.template.response import TemplateResponse

        from payments.models import Refund
        from payments.refunds import REFUNDABLE_FULFILMENT, RefundError, create_refund, refundable
        from pricing.money import format_eur

        if not request.user.has_perm("payments.add_refund"):
            raise PermissionDenied
        order = get_object_or_404(Order, pk=pk)
        left = refundable(order)
        lines = list(order.lines.select_related("fulfilment__merchant").order_by("pk"))
        never_shipped = {Fulfilment.Status.REJECTED, Fulfilment.Status.TIMED_OUT}
        error = ""
        values = {}
        if request.method == "POST":
            items = []
            try:
                for li in lines:
                    raw = request.POST.get(f"qty-{li.pk}", "0").strip() or "0"
                    values[li.pk] = raw
                    qty = int(raw)
                    if qty:
                        items.append((li, qty))
            except ValueError:
                error = "Mengen bitte als ganze Zahlen angeben."
            if not error:
                try:
                    refund = create_refund(
                        order,
                        items,
                        reason=request.POST.get("reason", ""),
                        shipping=bool(request.POST.get("shipping")),
                        actor=request.user,
                    )
                except RefundError as exc:
                    error = str(exc)
                else:
                    level = (
                        messages.SUCCESS
                        if refund.status == Refund.Status.SUCCEEDED
                        else messages.WARNING
                    )
                    messages.add_message(
                        request,
                        level,
                        f"{format_eur(refund.amount_cents)} an Stripe übergeben: "
                        f"{refund.get_status_display()}.",
                    )
                    return redirect("admin:orders_order_change", order.pk)
        rows = [
            {
                "line": li,
                "unit": format_eur(li.unit_gross_cents),
                "left": left[li.pk],
                "status": li.fulfilment.get_status_display() if li.fulfilment else "–",
                "allowed": bool(li.fulfilment and li.fulfilment.status in REFUNDABLE_FULFILMENT),
                "value": values.get(
                    li.pk,
                    left[li.pk] if li.fulfilment and li.fulfilment.status in never_shipped else 0,
                ),
            }
            for li in lines
        ]
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "original": order,
            "title": f"Erstattung für {order.number}",
            "rows": rows,
            "error": error,
            "reason": request.POST.get("reason", ""),
            "shipping": format_eur(order.shipping_cents) if order.shipping_cents else "",
        }
        return TemplateResponse(request, "admin/orders/order/refund.html", context)


@admin.register(Fulfilment)
class FulfilmentAdmin(admin.ModelAdmin):
    list_display = ["order", "merchant", "status", "created_at", "notified_at"]
    list_filter = ["status", "merchant"]
    # Status changes go through orders.services, never through a form field.
    fields = [
        "order",
        "merchant",
        "status",
        "created_at",
        "confirmed_at",
        "shipped_at",
        "carrier",
        "tracking_number",
        "rejection_reason",
        "notified_at",
        "reminded_at",
        "link_expires_at",
    ]
    readonly_fields = fields
    actions = ["resend_merchant_link"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Händler-Link neu senden (alter Link wird ungültig)")
    def resend_merchant_link(self, request, queryset):
        from django.db import transaction

        from merchants.services import _schedule_new_order_email

        sent = 0
        for f in queryset.filter(status__in=["awaiting_merchant", "confirmed"]):
            with transaction.atomic():
                _schedule_new_order_email(f)
            sent += 1
        self.message_user(request, f"{sent} Link(s) neu gesendet.")


@admin.register(ShippingPolicy)
class ShippingPolicyAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ["fee_cents", "free_from_cents"]

    def has_add_permission(self, request):
        return not ShippingPolicy.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FulfilmentPolicy)
class FulfilmentPolicyAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ["reminder_after_hours", "timeout_after_hours", "link_valid_days"]

    def has_add_permission(self, request):
        return not FulfilmentPolicy.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
