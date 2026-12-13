from django.contrib import admin, messages
from django.utils.html import format_html

from audit.admin import AuditedAdminMixin

from .models import Invoice, SellerProfile
from .services import InvoiceBlocked, cancel_invoice


@admin.register(SellerProfile)
class SellerProfileAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ["legal_name", "city", "tax_number", "vat_id"]

    def has_add_permission(self, request):
        return not SellerProfile.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ["number", "kind", "order", "gross_cents", "issued_at", "pdf_link"]
    list_filter = ["kind"]
    search_fields = ["number", "order__number"]
    readonly_fields = [f.name for f in Invoice._meta.fields] + ["pdf_link"]
    actions = ["create_cancellation"]

    @admin.display(description="PDF")
    def pdf_link(self, obj):
        return format_html('<a href="{}">PDF</a>', f"pdf/{obj.pk}/") if obj.pk else ""

    def get_urls(self):
        from django.http import FileResponse
        from django.shortcuts import get_object_or_404
        from django.urls import path

        def pdf_view(request, pk):
            inv = get_object_or_404(Invoice, pk=pk)
            return FileResponse(
                inv.pdf.open("rb"), content_type="application/pdf", filename=f"{inv.number}.pdf"
            )

        return [
            path(
                "pdf/<int:pk>/", self.admin_site.admin_view(pdf_view), name="invoicing_invoice_pdf"
            )
        ] + super().get_urls()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.method in ("GET", "HEAD")

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Stornorechnung erstellen")
    def create_cancellation(self, request, queryset):
        for inv in queryset:
            try:
                storno = cancel_invoice(inv, reason="Storno über die Verwaltung")
                self.message_user(request, f"{storno.number} storniert {inv.number}.")
            except InvoiceBlocked as exc:
                self.message_user(request, str(exc), level=messages.ERROR)
