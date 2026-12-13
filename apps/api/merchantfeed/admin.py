from django.contrib import admin

from .models import MerchantSyncState


@admin.register(MerchantSyncState)
class MerchantSyncStateAdmin(admin.ModelAdmin):
    list_display = ["offer_id", "synced_at"]
    readonly_fields = ["offer_id", "payload_hash", "synced_at"]

    def has_add_permission(self, request):
        return False
