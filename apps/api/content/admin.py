from django.contrib import admin

from audit.admin import AuditedAdminMixin

from .models import LegalPage, LegalPageVersion


class VersionInline(admin.TabularInline):
    model = LegalPageVersion
    extra = 0
    fields = ["number", "title", "effective_from", "created_at"]
    readonly_fields = fields
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(LegalPage)
class LegalPageAdmin(admin.ModelAdmin):
    list_display = ["slug", "current"]
    inlines = [VersionInline]

    @admin.display(description="Gültige Version")
    def current(self, obj):
        v = obj.current_version()
        return f"v{v.number} seit {v.effective_from:%d.%m.%Y}" if v else "keine"


@admin.register(LegalPageVersion)
class LegalPageVersionAdmin(AuditedAdminMixin, admin.ModelAdmin):
    """Add a new version to change a text. Existing versions stay as they were."""

    list_display = ["page", "number", "title", "effective_from"]
    list_filter = ["page"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in LegalPageVersion._meta.fields] if obj else ["number"]

    def has_change_permission(self, request, obj=None):
        return obj is None  # existing versions are view-only

    def has_delete_permission(self, request, obj=None):
        return False
