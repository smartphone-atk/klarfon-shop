from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django_otp import devices_for_user
from django_otp.admin import OTPAdminAuthenticationForm
from django_otp.models import Device

from merchants.ratelimit import over_limit


class LoginForm(OTPAdminAuthenticationForm):
    """django-otp's admin form, but a user with a single device need not pick it."""

    def _chosen_device(self, user):
        device = super()._chosen_device(user)
        if device is None and not self.cleaned_data.get("otp_device"):
            mine = list(devices_for_user(user))
            if len(mine) == 1:
                device = Device.from_persistent_id(mine[0].persistent_id, for_verify=True)
        return device


class KlarfonAdminSite(admin.AdminSite):
    """Django admin with two-factor login (django-otp) and a login rate limit (ADR 0014)."""

    site_header = "Klarfon Verwaltung"
    site_title = "Klarfon"

    def has_permission(self, request):
        if not super().has_permission(request):
            return False
        return not settings.ADMIN_REQUIRE_2FA or request.user.is_verified()

    def login(self, request, extra_context=None):
        if request.method == "POST" and over_limit("ADMIN_LOGIN_RATE", "admin-login", request):
            return HttpResponse("Zu viele Anmeldeversuche. Bitte später erneut.", status=429)
        if settings.ADMIN_REQUIRE_2FA:
            self.login_form = LoginForm
            self.login_template = "otp/admin111/login.html"
        else:
            self.login_form = self.login_template = None
        return super().login(request, extra_context)

    index_template = "admin/klarfon_index.html"

    def index(self, request, extra_context=None):
        """The start page shows how many things need a person (ADR 0023)."""
        from orders.attention import GROUPS, needs_attention

        found = needs_attention()
        counts = [(label, len(found[key])) for key, label in GROUPS if found[key]]
        return super().index(request, {**(extra_context or {}), "attention": counts})

    def get_urls(self):
        from django.urls import path

        return [path("offen/", self.admin_view(self.open_items), name="open_items")] + (
            super().get_urls()
        )

    def open_items(self, request):
        from django.template.response import TemplateResponse

        from orders.attention import GROUPS, needs_attention

        found = needs_attention()
        groups = [(label, [_row(key, item) for item in found[key]]) for key, label in GROUPS]
        context = {**self.each_context(request), "title": "Offene Vorgänge", "groups": groups}
        return TemplateResponse(request, "admin/open_items.html", context)


def _row(key, item):
    """One line on the open-items page, whatever the item is."""
    from django.urls import reverse

    from orders.models import Order
    from withdrawals.models import Return, WithdrawalRequest
    from withdrawals.returns import refund_deadline

    order = item if isinstance(item, Order) else item.order
    row = {
        "number": order.number if order else getattr(item, "reference", ""),
        "order_url": reverse("admin:orders_order_change", args=[order.pk]) if order else "",
        "status": item.get_status_display() if hasattr(item, "get_status_display") else "",
        "since": getattr(item, "created_at", None) or getattr(item, "received_at", None),
        "detail": "",
        "action_url": "",
        "action_label": "",
    }
    if isinstance(item, WithdrawalRequest):
        row["status"] = f"Widerruf {item.reference}"
        row["detail"] = f"Erstatten bis {refund_deadline(item):%d.%m.%Y}"
        row["action_url"] = reverse("admin:withdrawals_withdrawalrequest_change", args=[item.pk])
        row["action_label"] = "Rücksendung anlegen" if order else "Bestellung zuordnen"
    elif isinstance(item, Return):
        row["detail"] = (
            f"{item.fulfilment.merchant.name} · an {item.get_destination_display()} · "
            f"Erstatten bis {refund_deadline(item.withdrawal):%d.%m.%Y}"
        )
        row["action_url"] = reverse("admin:withdrawals_return_handle", args=[item.pk])
        row["action_label"] = "Erstatten" if key == "returns_ready" else "Bearbeiten"
    elif key in ("awaiting", "overdue", "to_refund"):
        row["detail"] = item.merchant.name
        if key == "to_refund":
            row["action_url"] = reverse("admin:orders_order_refund", args=[order.pk])
            row["action_label"] = "Erstatten"
    elif key == "refunds_manual_due":
        row["detail"] = item.error or item.reason
        row["action_url"] = reverse("admin:payments_refund_manual", args=[item.pk])
        row["action_label"] = "Manuell erstattet"
    elif key != "no_invoice":
        row["detail"] = item.error or item.reason
        row["action_url"] = reverse("admin:payments_refund_change", args=[item.pk])
        row["action_label"] = "Erstattung ansehen"
    return row
