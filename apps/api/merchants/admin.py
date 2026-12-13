from django.contrib import admin

from .models import MerchantPayout


@admin.register(MerchantPayout)
class MerchantPayoutAdmin(admin.ModelAdmin):
    """Read-only record; payouts are entered on the Abrechnung page (ADR 0025)."""

    list_display = ["merchant", "month_label", "gross_cents", "paid_on", "reference", "recorded_by"]
    list_filter = ["year", "merchant"]

    @admin.display(description="Monat")
    def month_label(self, obj):
        return f"{obj.month:02d}/{obj.year}"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
