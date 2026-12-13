from django.contrib import admin

from audit.admin import AuditedAdminMixin

from .models import (
    Brand,
    DeviceModel,
    Merchant,
    Offer,
    Part,
    PartImage,
    PartSlugAlias,
    PartSpec,
)


class OfferInline(admin.TabularInline):
    model = Offer
    extra = 0
    can_delete = False  # deactivate instead; order lines reference offers


class PartImageInline(admin.TabularInline):
    model = PartImage
    extra = 0
    fields = ["image", "alt_de", "position", "width", "height"]
    readonly_fields = ["width", "height"]


@admin.register(PartImage)
class PartImageAdmin(admin.ModelAdmin):
    list_display = ["part", "position", "width", "height"]
    autocomplete_fields = ["part"]
    change_list_template = "admin/catalog/partimage/change_list.html"

    def get_urls(self):
        from django.urls import path

        return [
            path(
                "import/",
                self.admin_site.admin_view(self.import_view),
                name="catalog_partimage_import",
            ),
        ] + super().get_urls()

    def import_view(self, request):
        """Photos from a ZIP (ADR 0021): "check" only validates, "import" saves all or none."""
        from django.contrib import messages
        from django.core.exceptions import PermissionDenied
        from django.shortcuts import redirect
        from django.template.response import TemplateResponse

        from .image_import import ADMIN_MAX_FILES, import_images

        if not (self.has_add_permission(request) and self.has_delete_permission(request)):
            raise PermissionDenied
        context = {**self.admin_site.each_context(request), "opts": self.model._meta}
        context.update(title="Produktfotos aus ZIP importieren", max_files=ADMIN_MAX_FILES)
        upload = request.FILES.get("file")
        if request.method == "POST" and upload:
            commit = request.POST.get("action") == "import"
            result = import_images(
                upload, commit=commit, actor=request.user, max_files=ADMIN_MAX_FILES
            )
            if commit and not result.errors:
                messages.success(request, f"{len(result.items)} Bilder gespeichert.")
                return redirect("admin:catalog_partimage_changelist")
            context.update(result=result, checked_name=upload.name)
        return TemplateResponse(request, "admin/catalog/partimage/import.html", context)


class PartSpecInline(admin.TabularInline):
    model = PartSpec
    extra = 0
    fields = ["label_de", "value_de", "position"]
    verbose_name_plural = "Technische Daten (gleiche Bezeichnung = eine Zeile im Vergleich)"


class SlugAliasInline(admin.TabularInline):
    model = PartSlugAlias
    extra = 0
    fields = ["slug", "created_at"]
    readonly_fields = ["slug", "created_at"]
    can_delete = False
    verbose_name_plural = "Former slugs (redirect here)"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Part)
class PartAdmin(AuditedAdminMixin, admin.ModelAdmin):
    audited_inline_models = (Offer,)
    list_display = ["title_de", "part_type", "sale_price_gross_cents", "active"]
    list_filter = ["part_type", "active", "devices__brand"]
    search_fields = ["title_de", "slug", "ean"]
    prepopulated_fields = {"slug": ["title_de"]}
    filter_horizontal = ["devices"]
    inlines = [PartImageInline, PartSpecInline, OfferInline, SlugAliasInline]
    change_list_template = "admin/catalog/part/change_list.html"

    def get_urls(self):
        from django.urls import path

        return [
            path(
                "import/",
                self.admin_site.admin_view(self.import_view),
                name="catalog_part_import",
            ),
            path(
                "import/vorlage.csv",
                self.admin_site.admin_view(self.import_template),
                name="catalog_part_import_template",
            ),
            path(
                "wix-export/",
                self.admin_site.admin_view(self.wix_export),
                name="catalog_part_wix_export",
            ),
        ] + super().get_urls()

    def wix_export(self, request):
        """Active parts as a Wix Stores import CSV, new product catalog (ADR 0029)."""
        from django.core.exceptions import PermissionDenied
        from django.http import HttpResponse

        from .wix_export import wix_csv

        if not self.has_view_permission(request):
            raise PermissionDenied
        response = HttpResponse(wix_csv(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="klarfon-wix-produkte.csv"'
        return response

    def import_view(self, request):
        """CSV import (ADR 0020): "check" only validates, "import" saves when no row fails."""
        from django.contrib import messages
        from django.core.exceptions import PermissionDenied
        from django.shortcuts import redirect
        from django.template.response import TemplateResponse

        from .importer import import_catalogue

        if not (self.has_add_permission(request) and self.has_change_permission(request)):
            raise PermissionDenied
        context = {**self.admin_site.each_context(request), "opts": self.model._meta}
        context["title"] = "Teile aus CSV importieren"
        upload = request.FILES.get("file")
        if request.method == "POST" and upload:
            commit = request.POST.get("action") == "import"
            result = import_catalogue(upload, commit=commit, actor=request.user)
            if commit and not result.errors:
                messages.success(
                    request, f"Import gespeichert: {result.created} neu, {result.updated} geändert."
                )
                return redirect("admin:catalog_part_changelist")
            context.update(result=result, checked_name=upload.name)
        return TemplateResponse(request, "admin/catalog/part/import.html", context)

    def import_template(self, request):
        from django.http import HttpResponse

        from .importer import template_csv

        response = HttpResponse(template_csv(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="klarfon-teile-vorlage.csv"'
        return response


@admin.register(Merchant)
class MerchantAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = [
        "name",
        "contact_email",
        "vat_status",
        "returns_deducted",
        "active",
        "statements",
    ]
    readonly_fields = ["statements"]
    change_list_template = "admin/catalog/merchant/change_list.html"

    @admin.display(description="Abrechnung (CSV)")
    def statements(self, obj):
        from django.utils import timezone
        from django.utils.html import format_html_join

        if not obj.pk:
            return ""
        today = timezone.localdate()
        prev = today.replace(day=1) - timezone.timedelta(days=1)
        return format_html_join(
            " · ",
            '<a href="/admin/catalog/merchant/{}/statement/{}/{}/">{:02d}/{}</a>',
            [(obj.pk, d.year, d.month, d.month, d.year) for d in (today, prev)],
        )

    def get_urls(self):
        from django.urls import path

        from merchants.admin_views import payouts_view, statement_view

        return [
            path(
                "abrechnung/",
                self.admin_site.admin_view(payouts_view(self)),
                name="catalog_merchant_payouts",
            ),
            path(
                "<int:pk>/statement/<int:year>/<int:month>/",
                self.admin_site.admin_view(statement_view),
                name="catalog_merchant_statement",
            ),
        ] + super().get_urls()


class DeviceModelInline(admin.TabularInline):
    model = DeviceModel
    extra = 0
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [DeviceModelInline]


@admin.register(DeviceModel)
class DeviceModelAdmin(admin.ModelAdmin):
    list_display = ["name", "brand", "slug"]
    list_filter = ["brand"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}
