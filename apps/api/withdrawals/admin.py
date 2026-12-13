from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path

from .models import Return, ReturnLine, ReturnPolicy, WithdrawalRequest
from .returns import (
    ReturnError,
    create_returns,
    mark_received,
    note_proof,
    refund_deadline,
    refund_return,
    returnable,
)


class ReturnInline(admin.TabularInline):
    model = Return
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ["fulfilment", "destination", "status", "proof", "refund", "created_at"]
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(WithdrawalRequest)
class WithdrawalRequestAdmin(admin.ModelAdmin):
    list_display = ["reference", "received_at", "order_number", "order", "handled"]
    list_filter = ["handled"]
    search_fields = ["reference", "order_number", "email"]
    readonly_fields = [
        "reference",
        "received_at",
        "refund_by",
        "name",
        "email",
        "order_number",
        "message",
        "order",
    ]
    inlines = [ReturnInline]
    change_form_template = "admin/withdrawals/withdrawalrequest/change_form.html"

    @admin.display(description="Erstatten bis (14 Tage)")
    def refund_by(self, obj):
        return refund_deadline(obj).strftime("%d.%m.%Y") if obj.pk else ""

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        return [
            path(
                "<int:pk>/ruecksendung/",
                self.admin_site.admin_view(self.create_return_view),
                name="withdrawals_withdrawalrequest_return",
            )
        ] + super().get_urls()

    def create_return_view(self, request, pk):
        """Pick the shipped lines that go back; one return per shipment (ADR 0027)."""
        if not request.user.has_perm("withdrawals.add_return"):
            raise PermissionDenied
        withdrawal = get_object_or_404(WithdrawalRequest.objects.select_related("order"), pk=pk)
        order = withdrawal.order
        error = ""
        left = returnable(order) if order else {}
        lines = (
            list(order.lines.select_related("fulfilment__merchant").order_by("pk")) if order else []
        )
        if request.method == "POST" and order:
            items = []
            for li in lines:
                try:
                    qty = int(request.POST.get(f"qty-{li.pk}", "0") or 0)
                except ValueError:
                    qty = -1
                if qty < 0:
                    error = "Mengen bitte als ganze Zahlen angeben."
                    break
                items.append((li, qty))
            if not error:
                try:
                    returns = create_returns(withdrawal, items, actor=request.user)
                except ReturnError as exc:
                    error = str(exc)
                else:
                    messages.success(
                        request,
                        f"{len(returns)} Rücksendung(en) angelegt. Kunde und Händler sind "
                        "informiert.",
                    )
                    return redirect("admin:withdrawals_withdrawalrequest_change", withdrawal.pk)
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "original": withdrawal,
            "title": f"Rücksendung anlegen: {withdrawal.reference}",
            "order": order,
            "rows": [
                {
                    "line": li,
                    "left": left.get(li.pk, 0),
                    "status": li.fulfilment.get_status_display() if li.fulfilment else "–",
                }
                for li in lines
            ],
            "deadline": refund_deadline(withdrawal),
            "error": error,
        }
        return render(request, "admin/withdrawals/withdrawalrequest/return.html", context)


class ReturnLineInline(admin.TabularInline):
    model = ReturnLine
    extra = 0
    can_delete = False
    readonly_fields = ["order_line", "qty"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Return)
class ReturnAdmin(admin.ModelAdmin):
    """Returns are created from a withdrawal and handled on their page (ADR 0027)."""

    list_display = ["withdrawal", "order", "fulfilment", "destination", "status", "created_at"]
    list_filter = ["status", "destination"]
    search_fields = ["withdrawal__reference", "order__number"]
    readonly_fields = [
        "withdrawal",
        "order",
        "fulfilment",
        "destination",
        "address",
        "status",
        "created_at",
        "received_at",
        "received_by",
        "proof",
        "refund",
    ]
    exclude = ["access_token_hash", "link_expires_at"]
    inlines = [ReturnLineInline]
    change_form_template = "admin/withdrawals/return/change_form.html"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.method in ("GET", "HEAD")

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        return [
            path(
                "<int:pk>/bearbeiten/",
                self.admin_site.admin_view(self.handle_view),
                name="withdrawals_return_handle",
            )
        ] + super().get_urls()

    def handle_view(self, request, pk):
        """Goods received, proof of sending, refund."""
        ret = get_object_or_404(
            Return.objects.select_related("withdrawal", "order", "fulfilment__merchant", "refund"),
            pk=pk,
        )
        error = ""
        if request.method == "POST":
            if not request.user.has_perm("payments.add_refund"):
                raise PermissionDenied
            action = request.POST.get("action")
            try:
                if action == "received":
                    mark_received(ret, actor=request.user)
                    messages.success(request, "Eingang erfasst.")
                elif action == "proof":
                    note_proof(ret, request.POST.get("proof", ""), actor=request.user)
                    messages.success(request, "Rücksendenachweis erfasst.")
                elif action == "refund":
                    refund = refund_return(ret, actor=request.user)
                    messages.success(
                        request, f"Erstattung an Stripe übergeben: {refund.get_status_display()}."
                    )
                else:
                    raise ReturnError("Unbekannte Aktion.")
            except ReturnError as exc:
                error = str(exc)
            else:
                return redirect("admin:withdrawals_return_handle", ret.pk)
            ret.refresh_from_db()
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "original": ret,
            "title": f"Rücksendung {ret.withdrawal.reference} – {ret.fulfilment.merchant.name}",
            "lines": ret.lines.select_related("order_line").order_by("pk"),
            "address": ret.address.splitlines(),
            "deadline": refund_deadline(ret.withdrawal),
            "can_refund": ret.status != Return.Status.REFUNDED
            or (ret.refund and ret.refund.status == "failed"),
            "ready": ret.status != Return.Status.EXPECTED or bool(ret.proof),
            "error": error,
        }
        return render(request, "admin/withdrawals/return/handle.html", context)


@admin.register(ReturnPolicy)
class ReturnPolicyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not ReturnPolicy.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
