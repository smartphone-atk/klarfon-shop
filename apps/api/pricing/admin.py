from django.contrib import admin

from audit.admin import AuditedAdminMixin

from .models import PurchaseTerms


@admin.register(PurchaseTerms)
class PurchaseTermsAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ["merchant", "part", "kind", "value", "valid_from", "valid_to"]
    list_filter = ["merchant", "kind"]
    search_fields = ["part__title_de", "merchant__name"]
    autocomplete_fields = ["part"]

    def has_delete_permission(self, request, obj=None):
        # Terms are ended with valid_to, never deleted, so history stays traceable.
        return False
